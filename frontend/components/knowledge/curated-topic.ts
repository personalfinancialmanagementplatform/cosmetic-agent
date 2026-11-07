import topic from "../../data/comedone-topic.json";
import { createCuratedModel } from "./curated-model.mjs";

// Uses the existing curated topic; no knowledge API or Neo4j fallback.
export const curatedTopic = createCuratedModel(topic);
