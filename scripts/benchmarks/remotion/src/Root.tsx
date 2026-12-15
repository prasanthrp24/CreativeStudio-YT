import { Composition } from "remotion";
import { Benchmark, DURATION_FRAMES } from "./Benchmark";

export const RemotionRoot = () => (
  <Composition
    id="Benchmark"
    component={Benchmark}
    durationInFrames={DURATION_FRAMES}
    fps={30}
    width={1280}
    height={720}
  />
);
