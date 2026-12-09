#!/bin/bash
set -e

echo "Starting post-create setup..."

# Locate the repo root dynamically
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"


cd "$PROJECT_ROOT"


# Run the centralized Alphable insallation script
echo "Installing Alphable..."
export VENV_DIR="$HOME/.venvs/alphable"

bash "$PROJECT_ROOT/install.sh"

# Activate the container's Python environment
source "$VENV_DIR/bin/activate"

# Install Node.js dependencies for Visualizer Frontend
if [ -d "visualizer/frontend" ]; then
    echo "Installing frontend dependencies..."
    cd visualizer/frontend
    npm install
    cd ../..
fi


echo "Post-create setup complete!"
