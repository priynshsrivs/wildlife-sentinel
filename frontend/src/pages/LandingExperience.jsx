import { useEffect, useRef, useState } from "react";
import {
  motion,
  useMotionTemplate,
  useMotionValue,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
  animate,
  useInView,
} from "framer-motion";
import {
  ArrowRight,
  AudioLines,
  BellRing,
  Camera,
  Crosshair,
  ShieldCheck,
} from "lucide-react";
import tiger from "../assets/tiger.webp";
import poacher from "../assets/poachers.webp";
import trail from "../assets/trespasser-bg.webp";
import "../styles/landing.css";

/*
 * Section scroll progress as a plain motion value. framer-motion otherwise
 * hands opacity and clip-path to the browser's native ScrollTimeline, which
 * mis-resolves these sticky offsets and leaves elements stuck at 0.
 */
function useSectionProgress(target, offset) {
  const { scrollYProgress } = useScroll({ target, offset });
  return useTransform(scrollYProgress, (v) => v);
}

/* Scroll-linked value that freezes at `still` when the visitor prefers less motion. */
function useScrollValue(progress, input, output, still, reduce) {
  const value = useTransform(progress, input, output);
  const fixed = useMotionValue(still ?? output[output.length - 1]);
  return reduce ? fixed : value;
}

/* Fine pointer = mouse or trackpad; touch screens follow the scroll instead. */
function useFinePointer() {
  const [fine, setFine] = useState(
    () => window.matchMedia?.("(hover: hover) and (pointer: fine)").matches ?? false,
  );
  useEffect(() => {
    const query = window.matchMedia?.("(hover: hover) and (pointer: fine)");
    if (!query) return undefined;
    const update = () => setFine(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return fine;
}

function Leaf({ className, d, rotate = 0 }) {
  return (
    <svg className={className} viewBox="0 0 400 400" aria-hidden="true" focusable="false">
      <g transform={`rotate(${rotate} 200 200)`}>
        <path d={d} />
      </g>
    </svg>
  );
}

const LEAF_A =
  "M40 380 C 60 250, 150 120, 330 40 C 300 170, 220 300, 40 380 Z M60 360 C 140 260, 220 160, 310 70";
const LEAF_B =
  "M20 300 C 120 180, 260 150, 390 190 C 300 260, 170 320, 20 300 Z";

/* ---------------------------------------------------------------- Hero */

function Hero({ onEnter, reduce, fine }) {
  const ref = useRef(null);
  const p = useSectionProgress(ref, ["start start", "end start"]);
  const px = useMotionValue(0);
  const py = useMotionValue(0);
  const sx = useSpring(px, { stiffness: 60, damping: 18 });
  const sy = useSpring(py, { stiffness: 60, damping: 18 });

  const bgScale = useScrollValue(p, [0, 1], [1.06, 1.22], 1.08, reduce);
  const bgY = useScrollValue(p, [0, 1], ["0%", "-5%"], "0%", reduce);
  const bgShiftX = useTransform(sx, (v) => v * -10);
  const bgShiftY = useTransform(sy, (v) => v * -8);
  const typeY = useScrollValue(p, [0, 0.6], [0, -140], 0, reduce);
  const typeOpacity = useScrollValue(p, [0.15, 0.55], [1, 0], 1, reduce);
  const fgY = useScrollValue(p, [0, 1], ["0%", "-38%"], "0%", reduce);
  const fgScale = useScrollValue(p, [0, 1], [1, 1.25], 1, reduce);
  const fgShiftX = useTransform(sx, (v) => v * 34);
  const fgShiftY = useTransform(sy, (v) => v * 22);
  const shade = useScrollValue(p, [0.3, 0.95], [0, 0.85], 0, reduce);

  function track(event) {
    if (!fine || reduce) return;
    const rect = event.currentTarget.getBoundingClientRect();
    px.set((event.clientX - rect.left) / rect.width - 0.5);
    py.set((event.clientY - rect.top) / rect.height - 0.5);
  }

  return (
    <section ref={ref} className="lx-hero" aria-labelledby="lx-hero-title" onPointerMove={track}>
      <div className="lx-sticky">
        <motion.div className="lx-hero-bg" style={{ scale: bgScale, y: bgY }}>
          <motion.img
            src={tiger}
            alt=""
            fetchPriority="high"
            style={{ x: bgShiftX, y: bgShiftY }}
          />
        </motion.div>
        <div className="lx-hero-atmos" aria-hidden="true">
          <i className="lx-shaft lx-shaft-a" />
          <i className="lx-shaft lx-shaft-b" />
          {Array.from({ length: 22 }, (_, n) => (
            <i
              key={n}
              className="lx-mote"
              style={{
                left: `${(n * 37) % 100}%`,
                top: `${(n * 53) % 90}%`,
                animationDelay: `${(n % 7) * -1.7}s`,
                animationDuration: `${9 + (n % 5) * 2}s`,
              }}
            />
          ))}
        </div>
        <motion.div className="lx-hero-copy" style={{ y: typeY, opacity: typeOpacity }}>
          <p className="lx-eyebrow">Wildlife Sentinel</p>
          <h1 id="lx-hero-title">
            Every reserve
            <br />
            needs a <em>night shift.</em>
          </h1>
          <p className="lx-lede">
            Sentinel watches with cameras and microphones, joins what it sees to what it
            hears, and tells rangers where to go.
          </p>
          <div className="lx-actions">
            <button type="button" className="lx-cta" onClick={onEnter}>
              Enter Sentinel <ArrowRight size={18} aria-hidden="true" />
            </button>
            <a className="lx-link" href="#lx-lens">
              See it work
            </a>
          </div>
        </motion.div>
        <motion.div
          className="lx-hero-fg"
          aria-hidden="true"
          style={{ y: fgY, scale: fgScale, x: fgShiftX }}
        >
          <motion.div className="lx-fg-inner" style={{ y: fgShiftY }}>
            <Leaf className="lx-leaf lx-leaf-1" d={LEAF_A} rotate={-8} />
            <Leaf className="lx-leaf lx-leaf-2" d={LEAF_B} rotate={14} />
            <Leaf className="lx-leaf lx-leaf-3" d={LEAF_A} rotate={160} />
            <Leaf className="lx-leaf lx-leaf-4" d={LEAF_B} rotate={-150} />
          </motion.div>
        </motion.div>
        <motion.div className="lx-hero-shade" style={{ opacity: shade }} aria-hidden="true" />
      </div>
    </section>
  );
}

/* ------------------------------------------------------------ Aperture */

function Aperture({ reduce }) {
  const ref = useRef(null);
  const p = useSectionProgress(ref, ["start start", "end end"]);
  const top = useScrollValue(p, [0.3, 0.76], [44, 0], 0, reduce);
  const side = useScrollValue(p, [0.3, 0.76], [34, 0], 0, reduce);
  const radius = useScrollValue(p, [0.3, 0.76], [6, 0], 0, reduce);
  const clip = useMotionTemplate`inset(${top}% ${side}% ${top}% ${side}% round ${radius}px)`;
  const imgScale = useScrollValue(p, [0, 1], [1.25, 1.05], 1.08, reduce);
  // The two short lines own the dark; they step aside as the frame fills.
  const lineA = useScrollValue(p, [0.02, 0.12, 0.44, 0.54], [0, 1, 1, 0], 1, reduce);
  const lineB = useScrollValue(p, [0.14, 0.24, 0.44, 0.54], [0, 1, 1, 0], 1, reduce);
  const lineC = useScrollValue(p, [0.78, 0.9], [0, 1], 1, reduce);
  const lineCy = useScrollValue(p, [0.78, 0.9], [28, 0], 0, reduce);

  return (
    <section ref={ref} className="lx-aperture" aria-labelledby="lx-aperture-title">
      <div className="lx-sticky">
        <motion.div className="lx-aperture-frame" style={{ clipPath: clip }} aria-hidden="true">
          <motion.img src={poacher} alt="" style={{ scale: imgScale }} />
        </motion.div>
        <div className="lx-aperture-copy">
          <h2 id="lx-aperture-title" className="lx-sr">
            Why reserves need Sentinel
          </h2>
          <motion.p className="lx-beat" style={{ opacity: lineA }}>
            A snare takes minutes to set.
          </motion.p>
          <motion.p className="lx-beat lx-beat-soft" style={{ opacity: lineB }}>
            A patrol takes hours to arrive.
          </motion.p>
        </div>
        <motion.p className="lx-aperture-after" style={{ opacity: lineC, y: lineCy }}>
          Most wildlife is lost in the gap between the two.
        </motion.p>
      </div>
    </section>
  );
}

/* ------------------------------------------------- Lens (signature move) */

const DETECTIONS = [
  { label: "person", score: "0.94", box: [39.7, 26.6, 19.2, 66.2] },
  { label: "person", score: "0.91", box: [23.4, 36.6, 12.7, 45.4] },
  { label: "person", score: "0.89", box: [60.9, 35.2, 14.6, 49.3] },
  { label: "rifle", score: "0.82", box: [53.1, 28.8, 3.6, 36.1], weapon: true },
  { label: "rifle", score: "0.77", box: [61.0, 35.9, 10.6, 30.3], weapon: true },
];

function Lens({ reduce, fine }) {
  const ref = useRef(null);
  const stage = useRef(null);
  const p = useSectionProgress(ref, ["start start", "end end"]);
  const pointerX = useMotionValue(46);
  const pointerY = useMotionValue(52);
  const springX = useSpring(pointerX, { stiffness: 140, damping: 22 });
  const springY = useSpring(pointerY, { stiffness: 140, damping: 22 });
  const [touched, setTouched] = useState(false);

  // Touch screens, and mice that have not moved yet, follow a path along the trail.
  const pathX = useTransform(p, [0.08, 0.32, 0.5, 0.68], [36, 48, 60, 50]);
  const pathY = useTransform(p, [0.08, 0.32, 0.5, 0.68], [55, 45, 50, 55]);
  const auto = !fine || !touched;
  // Reduced motion parks the lens over the figures.
  const parkedX = useMotionValue(48);
  const parkedY = useMotionValue(50);
  const parkedRadius = useMotionValue(20);
  const lx = reduce ? parkedX : auto ? pathX : springX;
  const ly = reduce ? parkedY : auto ? pathY : springY;

  const radius = useTransform(p, [0.04, 0.14, 0.7, 0.86], [0, 17, 17, 150]);
  const lensRadius = reduce ? parkedRadius : radius;
  const clip = useMotionTemplate`circle(${lensRadius}vmax at ${lx}% ${ly}%)`;
  const ringLeft = useMotionTemplate`${lx}%`;
  const ringTop = useMotionTemplate`${ly}%`;
  const ringSize = useMotionTemplate`calc(${lensRadius}vmax * 2)`;
  const ringOpacity = useScrollValue(p, [0.7, 0.82], [1, 0], 1, reduce);
  const introOpacity = useScrollValue(p, [0.02, 0.1, 0.62, 0.72], [0, 1, 1, 0], 1, reduce);
  const outroOpacity = useScrollValue(p, [0.84, 0.94], [0, 1], 1, reduce);
  const outroY = useScrollValue(p, [0.84, 0.94], [30, 0], 0, reduce);

  function track(event) {
    if (!fine || reduce) return;
    const rect = stage.current?.getBoundingClientRect();
    if (!rect) return;
    pointerX.set(((event.clientX - rect.left) / rect.width) * 100);
    pointerY.set(((event.clientY - rect.top) / rect.height) * 100);
    if (!touched) setTouched(true);
  }

  return (
    <section
      ref={ref}
      id="lx-lens"
      className="lx-lens"
      aria-labelledby="lx-lens-title"
      onPointerMove={track}
    >
      <div className="lx-sticky">
        <div className="lx-lens-stage" ref={stage} aria-hidden="true">
          <img className="lx-fill lx-lens-night" src={trail} alt="" />
          <motion.div className="lx-fill lx-lens-view" style={{ clipPath: clip }}>
            <img className="lx-fill" src={trail} alt="" />
            <div className="lx-scan" />
            {DETECTIONS.map((d, n) => (
              <span
                key={n}
                className={`lx-box ${d.weapon ? "lx-box-weapon" : ""}`}
                style={{
                  left: `${d.box[0]}%`,
                  top: `${d.box[1]}%`,
                  width: `${d.box[2]}%`,
                  height: `${d.box[3]}%`,
                }}
              >
                <b>
                  {d.label} {d.score}
                </b>
              </span>
            ))}
          </motion.div>
          <motion.div
            className="lx-lens-ring"
            style={{ left: ringLeft, top: ringTop, width: ringSize, height: ringSize, opacity: ringOpacity }}
          >
            <Crosshair size={18} />
          </motion.div>
        </div>
        <motion.div className="lx-lens-copy" style={{ opacity: introOpacity }}>
          <h2 id="lx-lens-title">
            Rangers see the dark. Sentinel sees <em>who is in it.</em>
          </h2>
          <p>{fine ? "Move your pointer across the trail." : "Keep scrolling along the trail."}</p>
        </motion.div>
        <motion.div className="lx-lens-outro" style={{ opacity: outroOpacity, y: outroY }}>
          <p className="lx-tag">
            <span className="lx-dot" /> Critical · eastern trail
          </p>
          <p className="lx-outro-line">Three people, two rifles. The rangers already have the alert.</p>
          <small>Illustrative scene. Detections are drawn for demonstration.</small>
        </motion.div>
      </div>
    </section>
  );
}

/* --------------------------------------------------------------- Fusion */

const WAVE =
  "M0 60 L40 60 L48 58 L56 62 L64 60 L120 60 L126 20 L132 100 L138 34 L144 86 L150 48 L156 70 L162 56 L170 62 L176 60 L230 60 L236 52 L242 66 L248 60 L300 60";

function Fusion({ reduce }) {
  const ref = useRef(null);
  const p = useSectionProgress(ref, ["start 0.85", "center 0.45"]);
  const draw = useScrollValue(p, [0, 0.7], [0, 1], 1, reduce);
  const verdict = useScrollValue(p, [0.65, 0.9], [0, 1], 1, reduce);
  const verdictScale = useScrollValue(p, [0.65, 0.9], [0.9, 1], 1, reduce);

  return (
    <section ref={ref} className="lx-fusion" aria-labelledby="lx-fusion-title">
      <div className="lx-fusion-copy">
        <h2 id="lx-fusion-title">Two senses. One verdict.</h2>
        <p>
          A camera can mistake a shadow for a person. A microphone can mistake thunder for a
          shot. Sentinel pairs what each one reports at the same place within a few seconds,
          and raises the alarm higher only when both agree.
        </p>
        <p className="lx-quiet">
          When one sense is missing, the incident says so instead of guessing.
        </p>
      </div>
      <div className="lx-fusion-art" aria-hidden="true">
        <svg viewBox="0 0 640 360" role="presentation">
          <defs>
            <linearGradient id="lx-lane" x1="0" x2="1">
              <stop offset="0" stopColor="#4ade80" stopOpacity="0.1" />
              <stop offset="1" stopColor="#4ade80" stopOpacity="0.9" />
            </linearGradient>
          </defs>
          <g className="lx-lane-label">
            <text x="0" y="62">CAMERA</text>
            <text x="0" y="250">MICROPHONE</text>
          </g>
          <motion.path
            d="M0 90 L150 90 C 230 90, 250 180, 340 180"
            className="lx-trace"
            style={{ pathLength: draw }}
          />
          <rect x="70" y="72" width="64" height="36" rx="4" className="lx-frame-box" />
          <motion.path
            d={WAVE}
            transform="translate(0 210)"
            className="lx-trace lx-trace-wave"
            style={{ pathLength: draw }}
          />
          <motion.path
            d="M300 270 C 320 270, 320 180, 340 180"
            className="lx-trace"
            style={{ pathLength: draw }}
          />
          <motion.path d="M340 180 L400 180" className="lx-trace lx-trace-out" style={{ pathLength: verdict }} />
        </svg>
        <motion.div className="lx-verdict" style={{ opacity: verdict, scale: verdictScale }}>
          <span>Fused</span>
          <strong>CRITICAL</strong>
          <small>person + gunshot · same site</small>
        </motion.div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------- Pipeline */

const STEPS = [
  {
    icon: Camera,
    title: "See",
    body: "YOLO runs beside each camera and flags people, vehicles and animals frame by frame.",
  },
  {
    icon: AudioLines,
    title: "Hear",
    body: "YAMNet listens in three-second windows for gunshots, chainsaws and engines.",
  },
  {
    icon: Crosshair,
    title: "Locate",
    body: "Arrival times at three microphones place a sound on the map, with an honest uncertainty circle.",
  },
  {
    icon: BellRing,
    title: "Alert",
    body: "Incidents reach the command center live. Edge nodes queue them offline and deliver each one exactly once.",
  },
];

function Pipeline({ reduce }) {
  const ref = useRef(null);
  const track = useRef(null);
  const [travel, setTravel] = useState(0);
  const p = useSectionProgress(ref, ["start start", "end end"]);

  useEffect(() => {
    const measure = () => {
      const el = track.current;
      if (!el) return;
      setTravel(Math.max(0, el.scrollWidth - window.innerWidth + 48));
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);

  const x = useScrollValue(p, [0.08, 0.92], [0, -travel], 0, reduce);

  return (
    <section ref={ref} className={`lx-pipeline ${reduce ? "is-static" : ""}`} aria-labelledby="lx-pipe-title">
      <div className="lx-sticky">
        <h2 id="lx-pipe-title">From the forest floor to the ranger&apos;s screen</h2>
        <motion.ol className="lx-track" ref={track} style={{ x }}>
          {STEPS.map(({ icon: Icon, title, body }) => (
            <li key={title} className="lx-card">
              <Icon size={30} aria-hidden="true" />
              <h3>{title}</h3>
              <p>{body}</p>
            </li>
          ))}
        </motion.ol>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------- Proof */

function Count({ value, reduce }) {
  const ref = useRef(null);
  const seen = useInView(ref, { once: true, amount: 0.6 });
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (reduce || !seen) return undefined;
    const controls = animate(0, value, {
      duration: 1.4,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (v) => setShown(Math.round(v)),
    });
    return () => controls.stop();
  }, [seen, value, reduce]);
  return <span ref={ref}>{(reduce ? value : shown).toLocaleString()}</span>;
}

function Proof({ stats, analytics, reduce }) {
  const figures = [
    ["Events recorded", stats?.total_events],
    ["Critical intrusions", stats?.critical_intrusions],
    ["Wildlife sightings", stats?.wildlife_sightings],
    ["Cameras online", stats?.active_camera_nodes],
  ].filter(([, v]) => Number.isFinite(v));
  const species = Object.entries(analytics?.species_distribution || {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6);
  const quiet = figures.every(([, v]) => !v);

  return (
    <section className="lx-proof" aria-labelledby="lx-proof-title">
      <p className="lx-eyebrow">Live from this reserve</p>
      <h2 id="lx-proof-title">{quiet ? "Quiet so far. Sentinel is listening." : "What Sentinel has logged here."}</h2>
      <dl className="lx-figures">
        {figures.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              <Count value={value} reduce={reduce} />
            </dd>
          </div>
        ))}
      </dl>
      {species.length > 0 && (
        <ul className="lx-species" aria-label="Most recorded species">
          {species.map(([name, count]) => (
            <li key={name}>
              {name.replace(/_/g, " ")} <span>{count}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- Close */

function Close({ onEnter, reduce }) {
  const ref = useRef(null);
  const p = useSectionProgress(ref, ["start end", "end end"]);
  const scale = useScrollValue(p, [0.2, 1], [1.1, 1.7], 1.35, reduce);
  const copy = useScrollValue(p, [0.45, 0.75], [0, 1], 1, reduce);
  const copyY = useScrollValue(p, [0.45, 0.75], [40, 0], 0, reduce);

  return (
    <section ref={ref} className="lx-close" aria-labelledby="lx-close-title">
      <div className="lx-sticky">
        <motion.img src={tiger} alt="" aria-hidden="true" className="lx-close-img" style={{ scale }} />
        <div className="lx-close-scrim" aria-hidden="true" />
        <motion.div className="lx-close-copy" style={{ opacity: copy, y: copyY }}>
          <h2 id="lx-close-title">Protect what can&apos;t speak.</h2>
          <button type="button" className="lx-cta lx-cta-lg" onClick={onEnter}>
            Enter Sentinel <ArrowRight size={20} aria-hidden="true" />
          </button>
          <p className="lx-sign">
            <ShieldCheck size={15} aria-hidden="true" /> Built for the people who protect the wild.
          </p>
        </motion.div>
      </div>
    </section>
  );
}

/* ----------------------------------------------------------------- Page */

export default function LandingExperience({ onEnter, stats, analytics }) {
  const reduce = useReducedMotion();
  const fine = useFinePointer();
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const update = () => setScrolled(window.scrollY > 40);
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, []);

  return (
    <div className="lx">
      <header className={`lx-nav ${scrolled ? "is-solid" : ""}`}>
        <span className="lx-brand">
          <ShieldCheck size={20} aria-hidden="true" /> Sentinel
        </span>
        <button type="button" className="lx-nav-cta" onClick={onEnter}>
          Enter Sentinel <ArrowRight size={15} aria-hidden="true" />
        </button>
      </header>
      <main>
        <Hero onEnter={onEnter} reduce={reduce} fine={fine} />
        <Aperture reduce={reduce} />
        <Lens reduce={reduce} fine={fine} />
        <Fusion reduce={reduce} />
        <Pipeline reduce={reduce} />
        <Proof stats={stats} analytics={analytics} reduce={reduce} />
        <Close onEnter={onEnter} reduce={reduce} />
      </main>
    </div>
  );
}
