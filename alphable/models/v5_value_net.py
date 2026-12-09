"""
Alphable V5 Multi-Head Residual Value & Win-Probability Network.

Reuses the V4 ResNet-18 board encoder, game state encoder, and cross-attention
fusion backbone, concatenates normalized static equity (static_equity / 50.0),
and predicts:
1. delta_pred in [-1.0, 1.0]: normalized residual PIMC equity correction.
2. wp_logit: unbounded win-probability logit.
"""

from __future__ import annotations

from typing import Tuple

import torch
import torch.nn as nn

from alphable.models.value_net import (
    CrossAttentionFusion,
    ResNet18BoardEncoder,
    StateEncoder,
)


class V5ValueNetwork(nn.Module):
    """Multi-head residual equity and win-probability network for Alphable V5."""

    def __init__(
        self,
        board_channels: int = 32,
        state_dim: int = 64,
        feature_dim: int = 512,
        num_heads: int = 8,
    ):
        super().__init__()
        self.board_encoder = ResNet18BoardEncoder(
            in_channels=board_channels, feature_dim=feature_dim
        )
        self.state_encoder = StateEncoder(in_dim=state_dim, feature_dim=feature_dim)
        self.fusion = CrossAttentionFusion(embed_dim=feature_dim, num_heads=num_heads)

        fused_with_static_dim = feature_dim + 1

        self.delta_head = nn.Sequential(
            nn.Linear(fused_with_static_dim, 128),
            nn.LayerNorm(128),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(128, 32),
            nn.GELU(),
            nn.Linear(32, 1),
            nn.Tanh(),
        )

        self.wp_head = nn.Sequential(
            nn.Linear(fused_with_static_dim, 128),
            nn.LayerNorm(128),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(128, 32),
            nn.GELU(),
            nn.Linear(32, 1),
        )

    def forward(
        self,
        board_tensor: torch.Tensor,
        state_vector: torch.Tensor,
        static_equity_norm: torch.Tensor,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Forward pass.

        Args:
            board_tensor: (B, 32, 15, 15)
            state_vector: (B, 64)
            static_equity_norm: (B, 1) normalized static equity (static_equity / 50.0)

        Returns:
            delta_pred: (B, 1) in [-1.0, 1.0]
            wp_logit: (B, 1) unbounded win-probability logit
        """
        if static_equity_norm.dim() == 1:
            static_equity_norm = static_equity_norm.unsqueeze(1)

        board_feat = self.board_encoder(board_tensor)
        state_feat = self.state_encoder(state_vector)
        fused = self.fusion(board_feat, state_feat)
        shared = torch.cat([fused, static_equity_norm], dim=-1)
        delta_pred = self.delta_head(shared)
        wp_logit = self.wp_head(shared)
        return delta_pred, wp_logit

    @torch.no_grad()
    def evaluate_batch(
        self,
        board_tensors: torch.Tensor,
        state_vectors: torch.Tensor,
        static_equities: torch.Tensor,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """Convenience inference method accepting raw static_equities (divides by 50.0)."""
        self.eval()
        if static_equities.dim() == 1:
            static_equities = static_equities.unsqueeze(1)
        static_equity_norm = static_equities / 50.0
        return self(board_tensors, state_vectors, static_equity_norm)
