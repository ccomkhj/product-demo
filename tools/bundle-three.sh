#!/bin/sh
# Rebuilds assets/three.min.js, so a 3D stage page can use three.js without a network or a build step.
# Run it only to change the version or the exports below; needs node and npm.
set -eu
version=0.188.0
out="$(cd "$(dirname "$0")/.." && pwd)/assets/three.min.js"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"
npm init -y >/dev/null
npm install --silent "three@$version" esbuild
cat > entry.js <<'JS'
export {
  AdditiveBlending, AmbientLight, BoxGeometry, BufferAttribute, BufferGeometry, CanvasTexture, CatmullRomCurve3, CircleGeometry, Color, CylinderGeometry, DirectionalLight, DoubleSide,
  Euler, ExtrudeGeometry, Group, HemisphereLight, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial,
  MeshStandardMaterial, Object3D, PCFShadowMap, PMREMGenerator, Path, PerspectiveCamera, PlaneGeometry, Quaternion, Raycaster,
  RepeatWrapping, SRGBColorSpace, Scene, ShaderChunk, ShadowMaterial, Shape, ShapeGeometry, SphereGeometry, Spherical, TorusGeometry, TubeGeometry, Vector2, Vector3,
  WebGLRenderer,
} from "three";
JS
npx esbuild entry.js --bundle --minify --format=iife --global-name=THREE --legal-comments=none \
  --banner:js="/*! three.js $version, MIT, Copyright 2010-2026 three.js authors, https://threejs.org. A subset: see tools/bundle-three.sh. */" \
  --outfile="$out"
