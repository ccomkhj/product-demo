#!/bin/sh
# Rebuilds assets/vrm.min.js, so a page can show a ready-made character without a network or a build step.
# It has a three.js of its own, because the loaders need far more of it than assets/three.min.js keeps.
# Run it only to change a version or the exports below; needs node and npm.
set -eu
three=0.188.0
vrm=3.7.0
out="$(cd "$(dirname "$0")/.." && pwd)/assets/vrm.min.js"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"
npm init -y >/dev/null
npm install --silent "three@$three" "@pixiv/three-vrm@$vrm" esbuild
cat > entry.js <<'JS'
import * as THREE from "three";
export { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
export { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
export { THREE };
JS
npx esbuild entry.js --bundle --minify --format=iife --global-name=VRMKit --legal-comments=none \
  --banner:js="/*! three.js $three, MIT, Copyright 2010-2026 three.js authors, https://threejs.org. three-vrm $vrm, MIT, Copyright 2019-2026 pixiv Inc., https://github.com/pixiv/three-vrm. See tools/bundle-vrm.sh. */" \
  --outfile="$out"
