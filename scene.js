// The same script can be inserted again when Streamlit reruns.
(() => {
  let canvas = document.querySelector(".stage #celebration");
  if (!canvas || canvas.dataset.initialized) return;
  canvas.dataset.initialized = "true";

  // Evaluate the folded surface, moving lights and loose strands in the vertex shader.
  // gl_VertexID indexes a strip along the loop, gl_InstanceID indexes the folds across it.
  const vertex = `#version 300 es
    precision highp float;
    uniform vec2 scale, rotation, cursor;
    uniform float t, open, pixels;
    uniform int rows, kind;
    out vec3 world;
    out vec2 uv;
    out float intensity, seed;
    const float tau = 6.28318530718;

    float noise(float v) {
      vec3 a = fract(vec3(v) * vec3(0.1031, 0.1030, 0.0973));
      a += dot(a, a.yzx + 33.33);
      return fract((a.x + a.y) * a.z);
    }
    mat2 turn(float a) { return mat2(cos(a), sin(a), -sin(a), cos(a)); }

    vec3 fold(float a, float v) {
      float b = a * 3. + .8 * v - .65 * sin(t * .44);
      float c = a * 2. - v * .6 + .6 * sin(t * .58);
      float radius = .664 + .128 * sin(b) + .08 * cos(c) + v * (.19 + .15 * cos(c + .8));
      float z = .31 * sin(c + .8 * v) + .12 * cos(b + t * .3) + .28 * v * sin(b);
      radius += open * (.21 + .12 * sin(b + v * 3.));
      z += open * .38 * v;
      return vec3(radius * vec2(cos(a), sin(a)), z);
    }

    void main() {
      float id = float(gl_VertexID + 197);
      seed = noise(id);
      float r1 = noise(id + 1898.);
      float r2 = noise(id + 1630.);
      intensity = 1.;
      if (kind <= 0) {
        float a = tau * float(gl_VertexID / 2) / 256.;
        float v = float(gl_InstanceID + gl_VertexID % 2) * 2. / float(rows) - 1.;
        uv = vec2(a, v);
        world = fold(a, v);
        if (kind == -1) {
          world.yz = turn(-1.3) * world.yz;
          world.xy = turn(.75) * world.xy;
          world *= .82;
        }
      } else if (kind == 3) {
        uv = vec2(gl_VertexID % 2, gl_VertexID / 2) * 2. - 1.;
        world = vec3(uv, 0.);
        gl_Position = vec4(uv * scale, 0., 1.);
        return;
      } else if (kind == 4) {
        float a = tau * float(gl_VertexID) / 256.;
        float i = float(gl_InstanceID);
        world = vec3(cos(a), sin(a), 0.) * (1.21 - .24 * i + .16 * open);
        world.yz = turn(1.34 + .8 * i + .16 * sin(t * .2)) * world.yz;
        world.xy = turn(-.17 + .53 * i) * world.xy;
        uv = vec2(a, i);
      } else {
        float a = tau * seed + t * (.1 + .037 * r1);
        float v = r2 * 2. - 1.;
        uv = vec2(a, v);
        if (kind == 1) {
          world = fold(a, v * 1.24);
          float drift = pow(r1, 6.) * .16;
          world += drift * vec3(cos(47. * id), sin(19. * id), sin(27. * id + t));
        } else {
          world = (vec3(seed, r1, r2) - .5) * vec3(3.2, 2.6, 1.8);
          world.y += .045 * sin(t * .6 + id);
          intensity = .64;
        }
        intensity *= (.65 + .35 * sin(id + t * (2. + r1)));
      }
      world.yz = turn(rotation.y) * world.yz;
      world.xz = turn(rotation.x) * world.xz;
      world.xy = turn(.32 + .12 * sin(.35 * t)) * world.xy;
      float focus = exp(-7. * dot(cursor - world.xy, cursor - world.xy));
      world.z += .14 * focus;
      intensity *= 1. + 2. * focus;
      float perspective = 4. / (4. - world.z);
      gl_Position = vec4(world.xy * perspective * scale, -.46 * world.z, 1.);
      gl_PointSize = pixels * perspective * (1.28 + 2.8 * pow(noise(id + 425.), 7.));
      if (kind == 1 && seed < .003) gl_PointSize *= 9.;
    }`;

  const fragment = `#version 300 es
    precision highp float;
    uniform highp int kind;
    uniform float t;
    in vec3 world;
    in vec2 uv;
    in float intensity, seed;
    out vec4 color;

    const vec3 red = vec3(1., .16, .046);
    const vec3 gold = vec3(1., .58, .22);
    const vec3 pearl = vec3(1., .93, .76);

    float thread(float p) {
      float d = fwidth(p);
      float line = abs(fract(p + .5) - .5);
      return (1. - smoothstep(.0, .055 + .8 * d, line)) * (.10 / (.1 + d));
    }

    void main() {
      float depth = smoothstep(-.75, .54, world.z);
      if (kind <= 0) {
        float a = uv.x, v = uv.y;
        vec3 n = normalize(cross(dFdx(world), dFdy(world)));
        float rim = pow(1. - abs(n.z), 3.);
        vec3 key = normalize(vec3(-.62, .7, .52));
        vec3 light = normalize(vec3(.8, -.45, .35));
        float shine = pow(abs(dot(n, key)), 10.) + .9 * pow(abs(dot(n, light)), 23.);
        float pulse = pow(.5 + .5 * cos(a * 3. - t * .75 + v), 12.);
        float fiber = v * 41. + .73 * sin(13. * v + a * 2. + t * .4) + .6 * sin(5. * v - a * 3.);
        float silk = thread(fiber) * 2.3 + .8 * thread(fiber * 1.72);
        float edge = smoothstep(.93, 1., abs(v));
        float band = .5 + .5 * cos(15. * v - a * 2. - t * .3);
        float luma = (.18 + .78 * shine + .56 * rim + .22 * band + .27 * pulse);
        luma *= (.16 + 1.6 * silk + edge) * intensity * (.5 + .72 * depth);
        float warmth = smoothstep(-.95, .75, .7 * v + .6 * sin(a * 2. + .3) - .53 * world.x);
        vec3 tint = mix(red, gold, warmth);
        tint = mix(tint, pearl, smoothstep(.26, .95, warmth + .32 * shine + .15 * rim));
        color = vec4(tint * luma, min(.82, .26 + .56 * luma));
      } else if (kind == 3) {
        vec2 d = uv;
        float r = length(d);
        float beam = exp(-190. * abs(d.y) - 6. * abs(d.x)) + exp(-275. * abs(d.x) - 9. * abs(d.y));
        float haze = exp(-r * 3.) * (1. - smoothstep(.5, 1., r));
        float core = .007 / (r * r + .0005);
        vec3 heat = core * .32 * vec3(1., .68, .34) + vec3(1., .31, .092) * haze * .61;
        heat += beam * .92 * gold + smoothstep(.74, 1., exp(-4. * r)) * pearl;
        color = vec4(heat, 0.);
      } else if (kind == 4) {
        float streak = pow(.5 + .5 * sin(uv.x * 2. + t), 28.);
        color = vec4(gold * (.14 + .6 * streak) * (.25 + depth), .1);
      } else {
        vec2 d = gl_PointCoord * 2. - 1.;
        float glow = (1. - smoothstep(.12, 1., length(d))) * intensity * (.4 + depth);
        if (kind == 1 && seed < .003) {
          float star = exp(-30. * abs(d.y) - 4. * abs(d.x)) + exp(-24. * abs(d.x) - 3. * abs(d.y));
          glow = (.07 * glow + star + exp(-8. * length(d))) * intensity;
        }
        color = vec4(mix(gold, pearl, seed) * glow, glow * .33);
      }
    }`;

  function webgl(gl) {
    const program = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(program));
    }
    gl.useProgram(program);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    const u = {};
    for (const key of ["scale", "rotation", "cursor", "t", "open", "pixels", "rows", "kind"]) {
      u[key] = gl.getUniformLocation(program, key);
    }
    return ({t, x, y, px, py, open, dpi, zoom, low}) => {
      const {width, height} = canvas;
      const scale = Math.min(width, height) * zoom * .84;
      gl.viewport(0, 0, width, height);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform2f(u.scale, scale / width, scale / height);
      gl.uniform2f(u.rotation, x, y);
      gl.uniform2f(u.cursor, px, py);
      gl.uniform1f(u.t, t);
      gl.uniform1f(u.open, open);
      gl.uniform1f(u.pixels, dpi);
      gl.uniform1i(u.kind, 2);
      gl.drawArrays(gl.POINTS, 0, low ? 800 : 1700);
      gl.uniform1i(u.kind, 4);
      gl.drawArraysInstanced(gl.LINE_STRIP, 0, 257, 3);

      const rows = low ? 34 : 64;
      gl.uniform1i(u.rows, rows);
      gl.uniform1i(u.kind, -1);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 514, rows);
      gl.uniform1i(u.kind, 3);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.uniform1i(u.kind, 0);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 514, rows);
      gl.uniform1i(u.kind, 1);
      gl.drawArrays(gl.POINTS, 0, low ? 3500 : 9300);
    };
  }

  // Software path for browsers with no WebGL 2. Draw a smaller set of projected
  // filaments directly on the canvas, keeping the same gesture and camera controls.
  function filaments(ctx) {
    const {sin, cos, PI} = Math;
    return ({t, x, y, open, dpi, zoom, low}) => {
      const {width, height} = canvas;
      const scale = Math.min(width, height) * zoom * .42;
      ctx.setTransform(1, 0, 0, 1, width / 2, height / 2);
      ctx.clearRect(-width / 2, -height / 2, width, height);
      ctx.globalCompositeOperation = "lighter";
      const light = ctx.createRadialGradient(0, 0, 0, 0, 0, scale);
      light.addColorStop(0, "#fffcaf");
      light.addColorStop(.04, "#ffae49");
      light.addColorStop(.12, "#ff521473");
      light.addColorStop(1, "#ff521400");
      ctx.fillStyle = light;
      ctx.fillRect(-scale, -scale, scale * 2, scale * 2);

      const count = low ? 52 : 96;
      const sx = sin(x), cx = cos(x), sy = sin(y), cy = cos(y);
      const ink = ctx.createLinearGradient(-scale, -scale, scale, scale);
      ink.addColorStop(0, "#ffeec6");
      ink.addColorStop(.38, "#ffbf5b");
      ink.addColorStop(.6, "#fa3c0d");
      ink.addColorStop(.84, "#ffefca");
      ctx.strokeStyle = ink;
      ctx.lineWidth = .65 * dpi;
      ctx.fillStyle = "#ffda8d";
      for (let i = 0; i < count; i++) {
        const v = 2 * i / count - 1;
        ctx.beginPath();
        for (let j = 0; j < 140; j++) {
          const a = 2 * PI * j / 140 + .1 * t;
          const b = 3 * a + .8 * v - .65 * sin(t * .44);
          const c = 2 * a - v * .6 + .6 * sin(t * .58);
          const r = .66 + .13 * sin(b) + v * (.19 + .15 * cos(c + .8)) + open * .24;
          const h = .32 * sin(c + .8 * v) + .28 * v * sin(b);
          const z = r * sin(a) * sy + h * cy;
          const depth = 4 / (4 - r * cos(a) * sx - z * cx);
          const u = (r * cos(a) * cx - z * sx) * scale * depth;
          const w = (h * sy - r * sin(a) * cy) * scale * depth;
          ctx.lineTo(u, w);
          if ((j * 17 + i * 19) % 23 === 0) {
            ctx.globalAlpha = .65;
            ctx.fillRect(u, w, dpi * depth, dpi * depth);
          }
        }
        ctx.closePath();
        ctx.globalAlpha = .27 + .23 * cos(13 * v - t);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    };
  }

  const stage = canvas.closest(".stage");
  const motion = stage.querySelector("#motion");
  const quality = stage.querySelector("#quality");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const modes = ["Авто", "Ultra", "Эконом"];
  let paused = reduce.matches, mode = 0;
  let gl = canvas.getContext("webgl2", {depth: false});
  let draw;
  if (gl) {
    try {
      draw = webgl(gl);
    } catch (error) {
      // A canvas with a WebGL context cannot be switched to 2D.
      console.warn("WebGL", error);
      const replacement = canvas.cloneNode(false);
      canvas.replaceWith(replacement);
      canvas = replacement;
      gl = null;
    }
  }
  if (!gl) draw = filaments(canvas.getContext("2d"));

  const events = new AbortController();
  const on = (target, type, listener) => target.addEventListener(type, listener, {signal: events.signal});
  const state = {t: 9.5, x: .2, y: -.29, zoom: 1, open: 0, px: -5, py: 0};
  const aim = {x: state.x, y: state.y, zoom: 1};
  let active = true, drag = null, frame = 0, last = 0, slowFrames = 0;
  let slow = !gl || navigator.hardwareConcurrency < 4 || matchMedia("(pointer: coarse)").matches;

  function resize() {
    state.low = mode === 2 || (mode === 0 && slow);
    const {clientWidth: width, clientHeight: height} = canvas;
    state.dpi = Math.min(window.devicePixelRatio, state.low ? 1.25 : 2,
      Math.sqrt((state.low ? 850000 : 3600000) / (width * height)));
    canvas.width = Math.round(width * state.dpi);
    canvas.height = Math.round(height * state.dpi);
    schedule();
  }

  function schedule() {
    if (!frame && active && !document.hidden && !gl?.isContextLost()) {
      frame = requestAnimationFrame(render);
    }
  }

  function render(now) {
    frame = 0;
    if (!canvas.isConnected || !active || document.hidden) return;
    const dt = last ? now - last : 16;
    if (!paused && state.low && last && dt < 31) {
      schedule();
      return;
    }
    last = now;
    if (!mode && !state.low && !paused) {
      // Ignore occasional long frames during page layout or tab changes.
      slowFrames = Math.max(0, slowFrames + (dt > 26 ? 1 : -1));
      if (slowFrames >= 24) {
        slow = true;
        resize();
      }
    }

    const ease = paused ? 1 : 1 - Math.exp(-dt / 100);
    if (!paused) {
      state.t += Math.min(dt, 50) * .00068;
      const bounds = stage.getBoundingClientRect();
      state.open += (Math.max(0, Math.min(1, -bounds.top / bounds.height)) - state.open) * ease;
    }
    const hover = !paused && !drag && state.px > -4;
    state.x += (aim.x + (hover ? .14 * state.px : 0) + .74 * state.open - state.x) * ease;
    state.y += (aim.y - (hover ? .12 * state.py : 0) + .27 * state.open - state.y) * ease;
    state.zoom += (aim.zoom * (1 + .48 * state.open) - state.zoom) * ease;
    draw(state);
    if (!paused) schedule();
  }

  function setPaused(value) {
    paused = value;
    motion.querySelector("span").textContent = paused ? "Запустить" : "Пауза";
    last = 0;
    schedule();
  }
  on(reduce, "change", () => setPaused(reduce.matches));
  on(motion, "click", () => setPaused(!paused));
  on(quality, "click", () => {
    mode = (mode + 1) % modes.length;
    quality.querySelector("span").textContent = modes[mode];
    last = 0;
    resize();
  });

  on(canvas, "pointerdown", event => {
    if (!event.isPrimary || event.button !== 0) return;
    canvas.setPointerCapture(event.pointerId);
    drag = {x: event.clientX, y: event.clientY, yaw: aim.x, pitch: aim.y};
  });
  on(canvas, "pointermove", event => {
    if (!event.isPrimary) return;
    const rect = canvas.getBoundingClientRect();
    const scale = Math.min(rect.width, rect.height) * .42;
    if (drag) {
      const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
      if (Math.hypot(dx, dy) > 5) drag.moved = true;
      if (drag.moved) {
        aim.x = drag.yaw - dx / scale * 2;
        aim.y = drag.pitch + dy / scale * 2;
        schedule();
      }
    } else if (!paused) {
      state.px = (event.clientX - rect.left - rect.width / 2) / (scale * state.zoom);
      state.py = (rect.top + rect.height / 2 - event.clientY) / (scale * state.zoom);
    }
  });
  on(canvas, "pointerleave", () => { state.px = -5; });
  on(canvas, "lostpointercapture", () => { drag = null; });
  on(canvas, "pointerup", event => {
    if (!event.isPrimary || !drag) return;
    if (!drag.moved) aim.zoom = aim.zoom > 1 ? 1 : 1.33;
    drag = null;
    schedule();
  });
  on(canvas, "keydown", event => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    switch (event.key) {
      case "ArrowUp": aim.y -= .2; break;
      case "ArrowDown": aim.y += .2; break;
      case "ArrowLeft": aim.x += .2; break;
      case "ArrowRight": aim.x -= .2; break;
      case "=": case "+": aim.zoom = Math.min(1.7, aim.zoom + .15); break;
      case "-": aim.zoom = Math.max(.65, aim.zoom - .15); break;
      case "0": Object.assign(aim, {x: .2, y: -.29, zoom: 1}); break;
      default: return;
    }
    event.preventDefault();
    schedule();
  });

  on(canvas, "webglcontextlost", event => event.preventDefault());
  on(canvas, "webglcontextrestored", () => { draw = webgl(gl); resize(); });
  on(document, "visibilitychange", () => { last = 0; schedule(); });
  const visibility = new IntersectionObserver(([entry]) => {
    active = entry.isIntersecting;
    last = 0;
    schedule();
  });
  const size = new ResizeObserver(() => {
    if (canvas.isConnected) return resize();
    cancelAnimationFrame(frame);
    size.disconnect();
    visibility.disconnect();
    events.abort();
  });
  visibility.observe(canvas);
  size.observe(canvas);
  setPaused(paused);
  resize();
})();
