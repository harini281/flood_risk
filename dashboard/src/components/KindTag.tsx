import { type Kind, KIND_WORDS } from "../property";

const MEANS: Record<Kind, string> = {
  official: "From a government map or record", observed: "Measured", estimated: "Worked out from other data, not measured",
  forecast: "A prediction", simulated: "A what-if picture, not a prediction",
};

/** Says what sort of information the reader is looking at. */
export function KindTag({ kind }: { kind: Kind }) {
  return <span className={`kind kind-${kind}`} title={MEANS[kind]}>{KIND_WORDS[kind]}</span>;
}
