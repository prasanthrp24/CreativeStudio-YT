import { AbsoluteFill, Img, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";

// 10 s at 30 fps: three scenes of 110 frames, overlapping by 10 frames (cross-fade).
const SCENE = 110;
const OVERLAP = 15; // 3*110 - 2*15 = 300 frames = 10.0 s at 30 fps
export const DURATION_FRAMES = 3 * SCENE - 2 * OVERLAP;

type Motion = "zoomIn" | "pan" | "zoomOut";

const Scene = ({ src, motion }: { src: string; motion: Motion }) => {
  const frame = useCurrentFrame();
  const t = frame / (SCENE - 1);
  const scale = motion === "zoomIn" ? 1 + 0.15 * t : motion === "zoomOut" ? 1.15 - 0.15 * t : 1.15;
  const x = motion === "pan" ? interpolate(t, [0, 1], [6.5, -6.5]) : 0;
  const opacity = interpolate(frame, [0, OVERLAP], [0, 1], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ opacity }}>
      <Img
        src={staticFile(src)}
        style={{ width: "100%", height: "100%", transform: `translateX(${x}%) scale(${scale})` }}
      />
    </AbsoluteFill>
  );
};

const SCENES: Array<[string, Motion]> = [
  ["scene1.png", "zoomIn"],
  ["scene2.png", "pan"],
  ["scene3.png", "zoomOut"],
];

export const Benchmark = () => (
  <AbsoluteFill style={{ backgroundColor: "black" }}>
    {SCENES.map(([src, motion], i) => (
      <Sequence key={src} from={i * (SCENE - OVERLAP)} durationInFrames={SCENE}>
        <Scene src={src} motion={motion} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
