/*
 * A ready-made character as the presenter: one from a VRM file, the open format for them, instead of the body character.js
 * builds. It gives character.js the same joints, so whoever stands there talks, points and looks in the same way.
 *
 *   readyMade(file)    { person, torso, neck, head, face, right, left, top, wide, tall, ready }, the pit of the neck at the origin.
 *                      All but the joints is known once `ready` is kept; before that there is nothing to see.
 *   .settle()          puts what character.js turned onto the file's bones; call it before drawing
 */
function readyMade(file) {
  const { THREE: T, GLTFLoader, VRMLoaderPlugin, VRMUtils } = VRMKit;
  const SHOWN = 3.05; // how much of the canvas's 3.2 units the visible part of the body fills
  const ROOM = 1.7; // how wide .demo-character is in the same units on a 16:9 page: subtitles and the scene keep clear of that
  const V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z);
  const person = new T.Group(), torso = new T.Group();
  person.add(torso);
  const loose = () => ({ rotation: new T.Euler() }); // a joint character.js turns, before it is any bone's
  const neck = loose(), head = loose(), turned = []; // turned: what puts each joint onto its bone
  const arm = (s) => ({
    s, from: V(s * 0.52, -0.27, -0.03), long: 1, bones: [0.54, 0.5], shoulder: null, elbow: null, wrist: null,
    fingers: Array.from({ length: 4 }, () => ({ knuckle: loose(), joint: loose() })), thumb: { knuckle: loose(), joint: loose() },
  });
  const right = arm(-1), left = arm(1);
  let vrm = null, ahOpens = true;

  const say = (name, v) => vrm.expressionManager?.setValue(name, v);
  function pose({ open, round, blink, gaze }) {
    if (!vrm) return;
    const rounded = ahOpens ? round : 1;
    say("aa", open * (1 - rounded) * 0.85);
    say("oh", open * rounded * 0.85);
    say("blink", blink);
    vrm.lookAt?.applier?.applyYawPitch(gaze[0] * 28, -gaze[1] * 18);
  }

  const world = (o) => { const q = new T.Quaternion(); for (; o && o !== torso; o = o.parent) q.premultiply(o.quaternion); return q; };
  /** Lets a bone be turned from how it rests, in the directions the viewer sees and not in the file's. */
  function turner(bone) {
    const rests = world(bone), above = world(bone.parent).invert();
    return (q) => bone.quaternion.copy(above).multiply(q).multiply(rests);
  }
  function follow(joint, bone) {
    const turn = turner(bone), q = new T.Quaternion();
    turned.push(() => turn(q.setFromEuler(joint.rotation)));
  }

  /** How far a mouth shape opens. In some files the "ah" is as good as shut, and nobody would see that one talk. */
  function opening(expression) {
    const ys = [0];
    for (const { primitives, index } of expression?.binds ?? []) for (const { geometry } of primitives ?? []) {
      const moved = geometry.morphAttributes.position?.[index];
      for (let i = 0; i < (moved?.count ?? 0); i++) ys.push(moved.getY(i));
    }
    return ys.reduce((a, b) => Math.max(a, b)) - ys.reduce((a, b) => Math.min(a, b));
  }

  const made = { person, torso, neck, head, face: { pose }, right, left, top: 1.66, wide: 0.8, tall: 3.2, settle };
  made.ready = load();
  return made;

  async function load() {
    const bytes = Uint8Array.from(atob(file), (c) => c.charCodeAt(0)).buffer, loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));
    const found = (await loader.parseAsync(bytes, "")).userData.vrm, root = found.scene, bone = (name) => found.humanoid.getNormalizedBoneNode(name);
    VRMUtils.rotateVRM0(found); // older files look away from the viewer
    torso.add(root);
    torso.updateMatrixWorld(true);
    root.traverse((o) => { if (o.isMesh) { o.frustumCulled = false; o.castShadow = true; } });

    const at = (b) => torso.worldToLocal(b.getWorldPosition(V())), box = new T.Box3().setFromObject(root, true);
    const pit = at(bone("neck") ?? bone("head")), high = box.max.y - pit.y, all = box.max.y - box.min.y;
    const scale = SHOWN / Math.min(all, Math.max(high * 3.1, all * 0.4)); // a grown-up down to the hips, a small one whole
    root.scale.multiplyScalar(scale);
    root.position.sub(pit).multiplyScalar(scale);
    torso.updateMatrixWorld(true);
    const mouth = (name) => opening(found.expressionManager?.getExpression(name));
    ahOpens = mouth("aa") > mouth("oh") / 2;

    if (bone("neck")) follow(neck, bone("neck")); // the format does not ask for one
    follow(head, bone("head"));
    const lowered = [];
    for (const a of [right, left]) {
      const side = a.s < 0 ? "right" : "left", chain = ["UpperArm", "LowerArm", "Hand"].map((n) => bone(side + n));
      [a.shoulder, a.elbow, a.wrist] = chain;
      const [from, middle, end, knuckle] = [...chain, bone(`${side}MiddleProximal`) ?? chain[2]].map(at);
      a.from.copy(from);
      a.bones = [from.distanceTo(middle), middle.distanceTo(end)];
      a.long = (a.bones[0] + a.bones[1]) / 1.04;
      // The file's arms are stretched out sideways with the palms down; character.js thinks of them hanging, palms to the front.
      const down = new T.Matrix4().makeBasis(V(0, -1), V(0, 0, 1), V(-1)), palm = V(0, -1);
      [[from, middle], [middle, end], [end, knuckle]].forEach(([one, next], i) => {
        const along = next.clone().sub(one), x = along.lengthSq() > 1e-6 ? along.normalize() : V(a.s), z = V().crossVectors(x, palm).normalize();
        const out = new T.Matrix4().makeBasis(x, V().crossVectors(z, x), z);
        chain[i].userData.hanging = new T.Quaternion().setFromRotationMatrix(down.clone().multiply(out.transpose())).multiply(world(chain[i]));
      });
      const inwards = V(0, 0, -a.s), q = new T.Quaternion();
      ["Index", "Middle", "Ring", "Little"].forEach((n, i) => [["Proximal", "knuckle"], ["Intermediate", "joint"], ["Distal", "joint"]].forEach(([part, of]) => {
        const b = bone(side + n + part);
        if (!b) return;
        const turn = turner(b);
        turned.push(() => turn(q.setFromAxisAngle(inwards, -a.fingers[i][of].rotation.x * 0.8)));
      }));
      lowered.push(() => turner(a.shoulder)(q.setFromAxisAngle(V(0, 0, 1), -a.s * 1.3)));
    }
    for (const lower of lowered) lower(); // how much room it needs with its arms down
    found.humanoid.update();
    torso.updateMatrixWorld(true);
    box.setFromObject(root, true);
    let hands = 0;
    for (const a of [right, left]) a.wrist.traverse((o) => { hands = Math.min(hands, at(o).y); });
    const beside = 0.18, over = 0.12, under = 0.1; // for an elbow that bends outwards, and above the head and below the fingertips
    const fit = Math.min(1, (ROOM - beside) / (box.max.x - box.min.x), (3.2 - over - under) / (high * scale - hands));
    root.scale.multiplyScalar(fit);
    root.position.multiplyScalar(fit);
    for (const a of [right, left]) {
      a.from.multiplyScalar(fit);
      a.bones = a.bones.map((length) => length * fit);
      a.long *= fit;
    }
    made.top = Math.max(high * scale * fit + over, 3.2 + box.min.y * fit); // one that is shown whole stands on the edge of the page
    made.wide = box.max.x * fit + beside;
    made.tall = Math.min(3.2, (box.max.y - box.min.y) * fit + over); // of what a page shows of it
    vrm = found;
  }

  function settle() {
    if (!vrm) return;
    for (const turn of turned) turn();
    vrm.humanoid.update();
    vrm.expressionManager?.update();
  }
}
