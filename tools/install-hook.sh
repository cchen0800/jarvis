#!/bin/zsh
# Install tools/post-receive as the Mini's deploy hook, keeping a backup.
# Run from the laptop:  ./tools/install-hook.sh
set -e
HOOK=/Users/chris/git/jarvis.git/hooks/post-receive
scp "$(dirname $0)/post-receive" mac-mini:/tmp/post-receive.new
ssh mac-mini "cp $HOOK $HOOK.bak.\$(date +%Y%m%d%H%M%S) 2>/dev/null || true
              mv /tmp/post-receive.new $HOOK && chmod +x $HOOK
              echo 'installed:'; head -3 $HOOK"
