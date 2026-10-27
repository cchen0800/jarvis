#!/bin/sh
# Makes web/motion.js: Framer Motion's small animate (framer-motion/dom/mini),
# its spring and its stagger in one file, as window.Motion. The phone remote
# wakes and sleeps the TV screen with it (web/remote.js, "the TV asleep").
# It takes framer-motion and esbuild from ui/node_modules (cd ui && npm ci).
# The worktree's own ui/node_modules comes first, then the main checkout's.
set -e
cd "$(dirname "$0")/.."
UI=ui
[ -x "$UI/node_modules/.bin/esbuild" ] || UI="$(git rev-parse --path-format=absolute --git-common-dir)/../ui"
VERSION=$(node -p "require('$UI/node_modules/framer-motion/package.json').version")
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
cat > "$TMP/entry.js" <<'EOF'
export { animate } from 'framer-motion/dom/mini';
export { spring, stagger } from 'framer-motion/dom';
EOF
NODE_PATH="$UI/node_modules" "$UI/node_modules/.bin/esbuild" "$TMP/entry.js" \
  --bundle --format=iife --global-name=Motion --minify --target=es2020,safari15 \
  --legal-comments=none \
  --banner:js="/* Framer Motion $VERSION (MIT, framer.com/motion): animate (the small one, from framer-motion/dom/mini), spring and stagger, as window.Motion. Made by tools/motion_build.sh; do not edit by hand. */" \
  --outfile=web/motion.js
