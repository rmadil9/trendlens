import { useEffect, useRef } from "react";
import { HEADLINE_ROWS } from "../data/headlines";
import { prefersReducedMotion } from "../utils/motion";

const ZOOM = 1.55;
const RIM = 12; // px of white ring around the glass
const ROW_HEIGHT = 60;

const between = (min, value, max) => Math.max(min, Math.min(max, value));

// Each row holds its headlines three times. Moving it by one third looks the
// same as not moving it, so the drift can loop without a visible jump.
function Rows() {
  return HEADLINE_ROWS.map((row, i) => (
    <div className="lens-row" data-row={i} key={i} style={{ top: 6 + i * ROW_HEIGHT }}>
      {[...row, ...row, ...row].map(([headline, outlet], j) => (
        <span className="lens-item" key={j}>
          {headline}
          <span className="lens-outlet">{outlet}</span>
        </span>
      ))}
    </div>
  ));
}

// Decoration: headlines drift by and a magnifying glass enlarges them. The glass
// holds a second, bigger copy of the rows, shifted to match what is behind it.
// Positions are written straight to the DOM: 60 React renders a second would be waste.
export default function HeadlineLens() {
  const stageRef = useRef(null);
  const lensRef = useRef(null);
  const glassRef = useRef(null);

  useEffect(() => {
    const stage = stageRef.current;
    const lens = lensRef.current;
    const glass = glassRef.current;
    const backRows = [...stage.querySelectorAll(".lens-back [data-row]")];
    const glassRows = [...glass.querySelectorAll("[data-row]")];
    const offsets = HEADLINE_ROWS.map((_, i) => -60 - i * 47);

    let pointer = null;
    let position = null;
    let clock = 0;
    let lastTime = 0;
    let frame = 0;

    function paint(dt) {
      const width = stage.offsetWidth;
      const height = stage.offsetHeight;
      if (!width) return;

      const size = Math.round(between(230, Math.min(width * 0.62, height * 0.7), 400));
      const radius = size / 2;
      const goal = pointer ?? {
        x: width * 0.5 + Math.sin(clock * 0.42) * width * 0.12,
        y: height * 0.42 + Math.sin(clock * 0.61 + 1) * height * 0.1,
      };
      position ??= { ...goal };
      // Without time passing (reduced motion) the glass jumps to the mouse.
      const ease = dt ? 1 - Math.exp(-dt * (pointer ? 9 : 2.4)) : pointer ? 1 : 0;
      position.x += (goal.x - position.x) * ease;
      position.y += (goal.y - position.y) * ease;
      const x = between(radius * 0.6, position.x, width - radius * 0.6);
      const y = between(radius * 0.7, position.y, height - radius * 0.7);

      // Read every width before writing, so the browser lays out only once.
      const loops = backRows.map((row) => row.offsetWidth / 3);
      loops.forEach((loop, i) => {
        offsets[i] += (i % 2 ? 1 : -1) * (14 + ((i * 7) % 17)) * dt;
        if (loop) offsets[i] = (((offsets[i] % loop) + loop) % loop) - loop;
        const transform = `translate3d(${offsets[i].toFixed(2)}px, 0, 0)`;
        backRows[i].style.transform = transform;
        glassRows[i].style.transform = transform;
      });

      lens.style.width = lens.style.height = `${size}px`;
      lens.style.transform = `translate3d(${x - radius}px, ${y - radius}px, 0)`;
      const center = radius - RIM;
      glass.style.transform = `translate(${center - x * ZOOM}px, ${center - y * ZOOM}px) scale(${ZOOM})`;
    }

    function tick(time) {
      const dt = prefersReducedMotion() ? 0 : Math.min(0.05, (time - (lastTime || time)) / 1000);
      lastTime = time;
      clock += dt;
      paint(dt);
      frame = requestAnimationFrame(tick);
    }

    function handleMove(e) {
      const box = stage.getBoundingClientRect();
      pointer = { x: e.clientX - box.left, y: e.clientY - box.top };
    }
    function handleLeave() {
      pointer = null;
    }

    // Runs only while visible, to save battery.
    const observer = new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(frame);
      lastTime = 0;
      if (entry.isIntersecting) frame = requestAnimationFrame(tick);
    });

    paint(0);
    observer.observe(stage);
    stage.addEventListener("pointermove", handleMove);
    stage.addEventListener("pointerleave", handleLeave);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      stage.removeEventListener("pointermove", handleMove);
      stage.removeEventListener("pointerleave", handleLeave);
    };
  }, []);

  return (
    <div className="lens-stage" ref={stageRef} aria-hidden="true">
      <div className="lens-back">
        <Rows />
      </div>
      <div className="lens" ref={lensRef}>
        <div className="lens-handle" />
        <div className="lens-rim" />
        <div className="lens-glass">
          <div className="lens-zoom" ref={glassRef}>
            <Rows />
          </div>
          <svg className="lens-shine" viewBox="0 0 100 100">
            <path d="M12 40A40 40 0 0 1 36 13" fill="none" stroke="#fff" strokeWidth="3.4" strokeLinecap="round" />
            <circle cx="44.5" cy="10.6" r="1.7" fill="#fff" />
          </svg>
        </div>
      </div>
    </div>
  );
}
