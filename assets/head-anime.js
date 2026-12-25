/*
 * The presenter's head as an anime portrait of a person: a drawing an image model made of their photo
 * (scripts/portrait.py), laid on a relief so it can turn, with patches of the same drawing for a shut eye and a
 * talking mouth.
 *
 *   animeHead(look)      { group, pose, right, ready }: 1 high, the chin at the origin; `right` is how far its hair
 *                        reaches there, `ready` once the pictures are in
 *   toon(colour, more, shine)   the flat material everything of this character is made of
 *   inked(root, width)   draws an ink line round everything in a group
 */
function toon(color, more = {}, shine = 0) {
  const T = THREE, m = new T.MeshStandardMaterial({ color, roughness: 1, ...more });
  m.onBeforeCompile = (s) => { // two tones with one edge between them, instead of light that falls off
    const plain = "reflectedLight.directDiffuse += irradiance * diffuseBRDF * ( 1.0 - F );", lights = T.ShaderChunk.lights_physical_pars_fragment;
    if (!lights.includes(plain)) throw new Error("this three.js lights surfaces in another way: see toon() in head-anime.js");
    s.fragmentShader = s.fragmentShader
      .replace("#include <lights_physical_pars_fragment>", lights.replace(plain, "reflectedLight.directDiffuse += smoothstep( 0.03, 0.1, dotNL ) * directLight.color;"))
      .replace("#include <opaque_fragment>", `float lit = smoothstep( 1.5, 1.9, dot( reflectedLight.directDiffuse, vec3( 0.3333 ) ) );
        outgoingLight = diffuseColor.rgb * mix( vec3( 0.66, 0.5, 0.52 ), vec3( 1.0 ), lit );
        outgoingLight *= 1.0 + ${shine.toFixed(2)} * lit * smoothstep( 0.9, 0.94, dot( normal, normalize( vec3( -0.35, 0.75, 0.6 ) ) ) );
        #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => `toon ${shine}`;
  return m;
}
function inked(root, width, color = "#2a1a1c") {
  const T = THREE, ink = new T.MeshBasicMaterial({ color, side: 1 }); // only its inside is seen, so it stands out as a line
  ink.onBeforeCompile = (s) => { s.vertexShader = s.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>\n transformed += normalize( normal ) * ${width.toFixed(4)};`)
    .replace("#include <project_vertex>", "#include <project_vertex>\n gl_Position.z += 0.0015 * gl_Position.w;"); }; // a little behind, or fingers that touch are full of specks
  ink.customProgramCacheKey = () => `ink ${width}`; // or every width is drawn as the first one
  const meshes = [];
  root.traverse((o) => { if (o.isMesh && !o.userData.plain) meshes.push(o); });
  for (const m of meshes) m.add(Object.assign(new T.Mesh(m.geometry, ink), { frustumCulled: false, userData: { plain: true } }));
}

/** Places in `drawn` are shares of the picture, from its upper left corner; sizes too. */
function animeHead(look) {
  const T = THREE, { drawn } = look.head, tall = drawn.height / drawn.width;
  const group = new T.Group(), waits = [];
  const picture = (name) => {
    const image = Object.assign(new Image(), { src: drawn[name] }), texture = new T.CanvasTexture(image);
    Object.assign(texture, { colorSpace: T.SRGBColorSpace, anisotropy: 8 });
    waits.push(image.decode().then(() => { texture.needsUpdate = true; }));
    return texture;
  };
  const uniforms = {
    lids: { value: picture("lids") }, mouths: { value: picture("mouths") },
    eyes: { value: drawn.eyes.flat() }, mouth: { value: drawn.mouth }, lip: { value: drawn.lip },
    gaze: { value: [0, 0] }, blink: { value: 0 }, lift: { value: 0 }, talk: { value: 0 }, open: { value: 0 }, round: { value: 0 },
  };
  const material = new T.MeshBasicMaterial({ map: picture("face"), transparent: true, alphaTest: 0.02, side: T.DoubleSide });
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    const drawing = `
      uniform sampler2D lids, mouths;
      uniform vec4 eyes[2], mouth;
      uniform vec2 gaze;
      uniform float lip, blink, lift, talk, open, round;
      // 1 inside a lid, fading out before its edge, so no seam shows; a mouth brings its own edge, which keeps off the jaw
      float inside(vec2 p) { vec2 e = smoothstep(vec2(0.0), vec2(0.14), p) * smoothstep(vec2(0.0), vec2(0.14), 1.0 - p); return e.x * e.y; }
      vec4 cell(sampler2D strip, float i, float n, vec2 p) { return texture2D(strip, vec2((i + clamp(p.x, 0.01, 0.99)) / n, 1.0 - p.y)); }
      vec4 drawnFace(vec2 at) {
        vec2 q = at;
        for (int i = 0; i < 2; i++) {
          vec2 far = (at - eyes[i].xy) / eyes[i].zw;
          float near = exp(-pow(dot(far * vec2(0.8, 0.62), far * vec2(0.8, 0.62)), 2.0));
          q.x -= gaze.x * 0.3 * eyes[i].z * near;
          q.y += gaze.y * 0.12 * eyes[i].w * near + far.y * eyes[i].w * near * 1.8 * min(blink * 2.0, 1.0);
          vec2 brow = far - vec2(0.0, -2.9);
          q.y += lift * 0.45 * eyes[i].w * exp(-dot(brow * vec2(0.5, 0.8), brow * vec2(0.5, 0.8)));
        }
        vec4 c = texture2D(map, vec2(q.x, 1.0 - q.y));
        for (int i = 0; i < 2; i++) {
          vec2 p = (at - eyes[i].xy) / (eyes[i].zw * vec2(3.2, 4.4)) + 0.5;
          c.rgb = mix(c.rgb, cell(lids, float(i), 2.0, p).rgb, inside(p) * smoothstep(0.4, 0.6, blink));
        }
        vec2 p = (at - mouth.xy) / mouth.zw;
        float wide = cell(mouths, 0.0, 3.0, p).a * talk;
        p.y = p.y < lip ? p.y : lip + (p.y - lip) * mix(mix(1.9, 1.0, smoothstep(0.1, 0.8, open)), 1.0, smoothstep(0.8, 1.0, p.y));
        vec3 speaks = mix(cell(mouths, 1.0, 3.0, p).rgb, cell(mouths, 2.0, 3.0, p).rgb, smoothstep(0.62, 0.72, round));
        c.rgb = mix(c.rgb, mix(cell(mouths, 0.0, 3.0, p).rgb, speaks, smoothstep(0.08, 0.14, open)), wide);
        return c;
      }
`;
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <map_pars_fragment>", `#include <map_pars_fragment>\n${drawing}`)
      .replace("#include <map_fragment>", "diffuseColor *= drawnFace(vec2(vMapUv.x, 1.0 - vMapUv.y));");
  };

  // The drawing bulges as a head does: the middle is nearer than the ears, the nose nearest.
  const g = new T.PlaneGeometry(1, 1, 48, 48), { position, uv } = g.attributes, [chinX, chinY] = drawn.chin, high = chinY * tall;
  const [left, right] = drawn.sides, middle = (left + right) / 2, wide = (right - left) / 2, [noseX, noseY] = drawn.nose;
  for (let i = 0; i < position.count; i++) {
    const x = uv.getX(i), y = 1 - uv.getY(i), over = Math.abs((x - middle) / wide) ** 2.2 + Math.abs((Math.min(y, chinY) - chinY * 0.55) / (chinY * 0.72)) ** 3;
    const drape = chinY > 0.95 ? 0 : 0.2 * Math.min(1, Math.max(0, (y - chinY + 0.1) / 0.15)) * (x < left + 0.3 * wide || x > right - 0.3 * wide); // long hair falls before the shoulders
    const nose = 0.1 * wide * Math.exp(-(((x - noseX) / (0.16 * wide)) ** 2) - (((y - noseY) * tall) / (0.24 * wide)) ** 2);
    position.setXYZ(i, (x - chinX) / high, ((chinY - y) * tall) / high, (0.62 * wide * Math.sqrt(Math.max(0, 1 - over)) + nose) / high + drape);
  }
  group.add(Object.assign(new T.Mesh(g, material), { renderOrder: 1 }));
  // The relief is flat behind, so a plain egg throws the head's shadow on the neck.
  const egg = new T.Mesh(new T.SphereGeometry(1, 24, 18), new T.MeshBasicMaterial({ colorWrite: false, depthWrite: false }));
  egg.scale.set((0.8 * wide) / high, 0.46, (0.6 * wide) / high);
  egg.position.set(0, 0.5, 0.2);
  egg.castShadow = true;
  group.add(egg);

  function pose({ open, round, teeth, blink, lift, gaze }) {
    uniforms.open.value = open;
    uniforms.round.value = round;
    uniforms.talk.value = Math.min(1, Math.max(0, (0.65 - teeth) / 0.3));
    uniforms.blink.value = blink;
    uniforms.lift.value = lift;
    uniforms.gaze.value = gaze;
  }
  return { group, pose, right: (1 - chinX) / high, ready: Promise.all(waits) };
}
