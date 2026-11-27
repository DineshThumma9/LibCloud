#!/bin/bash

SESSION="dev"

# 1. Start MongoDB container
echo "Starting MongoDB..."
docker start my-mongodb

# 2. Check if the session already exists
tmux has-session -t "$SESSION" 2>/dev/null

if [ $? != 0 ]; then
  # Create a new detached session running the backend in the top pane
  tmux new-session -d -s "$SESSION" -n "services" -c "$PWD/backend" \
    "ENV=dev uv run uvicorn app.main:app --reload; exec bash"

  # Split horizontally (-v) and run the frontend in the bottom pane
  tmux split-window -h -t "$SESSION:services" -c "$PWD/libcloud" \
    "npm run dev; exec bash"

  # Optional: equalize pane height or give backend more room
fi 

# 3. Attach to the session
tmux attach-session -t "$SESSION"
