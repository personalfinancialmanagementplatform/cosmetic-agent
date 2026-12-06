"use client";

import { useMemo, useState, type ReactNode, type CSSProperties } from "react";
import styles from "./MslModules.module.css";
import {
  FEATURE_COLORS, LEGEND_GRADIENT, MESH_VERTEX_COUNT, UNSEEN_COLOR, isFeature, mapPoint, mapViewBox, meshPaths, regionColor,
  type MeshGroup,
} from "./geometry";
import { FACE_SCALE, REGION_LABELS, REGION_SCALE, TWIN_REGION_IDS, type Twin, type TwinRegion, type TwinRegionId } from "./types";

const STATUS_TEXT: Record<Exclude<Twin["status"], "ok">, string> = {
  no_face: "未偵測到臉部", low_quality: "照片品質不足", unavailable: "分區分析暫時無法使用",
};

type Highlight = { active: TwinRegionId | null };
const percent = (value: number, min: number, max: number) => `${((Math.min(max, Math.max(min, value)) - min) / (max - min)) * 100}%`;

function groupClass(group: MeshGroup, active: TwinRegionId | null) {
  if (!active) return styles.region;
  return `${styles.region} ${group === active ? styles.active : styles.dim}`;
}

function MeshModule({ twin, preview, regions, active }: { twin: Twin; preview: string; regions: Map<TwinRegionId, TwinRegion> } & Highlight) {
  const [natural, setNatural] = useState<{ width: number; height: number } | null>(null);
  const landmarks = twin.landmarks && twin.landmarks.length >= MESH_VERTEX_COUNT ? twin.landmarks : null;
  const size = twin.image || natural;
  const paths = useMemo(() => {
    if (!landmarks || !size) return [];
    return meshPaths(index => [landmarks[index][0] * size.width, landmarks[index][1] * size.height]);
  }, [landmarks, size]);

  return <section className={styles.module} aria-labelledby="msl-mesh-title">
    <h3 id="msl-mesh-title">臉部網格</h3>
    {!landmarks ? <p className={styles.state} role="status">未取得臉部網格</p> :
      <div className={styles.photo} style={size ? { "--msl-ratio": `${size.width} / ${size.height}`, "--msl-aspect": size.width / size.height } as CSSProperties : undefined}>
        <img src={preview} alt="本次分析照片與臉部網格"
          onLoad={event => setNatural({ width: event.currentTarget.naturalWidth, height: event.currentTarget.naturalHeight })} />
        {size && <svg viewBox={`0 0 ${size.width} ${size.height}`} preserveAspectRatio="none" aria-hidden="true">
          {paths.map(({ group, d }) => isFeature(group)
            ? <path key={group} d={d} className={`${styles.meshLine} ${active ? styles.dim : ""}`} />
            : <path key={group} d={d} className={`${styles.meshFill} ${groupClass(group, active)}`} style={{ fill: regionColor(regions.get(group)) }} />)}
        </svg>}
      </div>}
  </section>;
}

function ScoreModule({ twin, active, setActive }: { twin: Twin; setActive: (id: TwinRegionId | null) => void } & Highlight) {
  const severity = twin.face?.severity ?? null;
  return <section className={styles.module} aria-labelledby="msl-score-title">
    <h3 id="msl-score-title">嚴重度</h3>
    <div className={styles.overall}>
      <div className={styles.overallHead}>
        <strong className={severity === null ? styles.unseenText : undefined}>{severity === null ? "未辨識" : Math.round(severity)}</strong>
        {twin.face?.refer && <span className={styles.refer} role="status">建議轉介</span>}
      </div>
      <div className={styles.scale} role="img" aria-label={severity === null ? `全臉嚴重度未辨識，範圍 ${FACE_SCALE.min} 到 ${FACE_SCALE.max}` : `全臉嚴重度 ${Math.round(severity)}，範圍 ${FACE_SCALE.min} 到 ${FACE_SCALE.max}，轉介 ${FACE_SCALE.refer}`}>
        <div className={styles.track}>
          <span className={styles.referZone} style={{ left: percent(FACE_SCALE.refer, FACE_SCALE.min, FACE_SCALE.max) }} />
          <span className={styles.referTick} style={{ left: percent(FACE_SCALE.refer, FACE_SCALE.min, FACE_SCALE.max) }} />
          {severity !== null && <span className={styles.marker} style={{ left: percent(severity, FACE_SCALE.min, FACE_SCALE.max) }} />}
        </div>
        <div className={styles.ticks} aria-hidden="true">
          <span>{FACE_SCALE.min}</span>
          <span className={styles.referLabel} style={{ left: percent(FACE_SCALE.refer, FACE_SCALE.min, FACE_SCALE.max) }}>轉介 {FACE_SCALE.refer}</span>
          <span>{FACE_SCALE.max}</span>
        </div>
      </div>
    </div>
    <ul className={styles.regions}>
      {TWIN_REGION_IDS.map(id => {
        const region = twin.regions.find(item => item.id === id);
        const seen = Boolean(region?.visible && region.severity !== null);
        const value = seen ? Math.round(region!.severity!) : null;
        const count = region?.visible && region.count !== null ? Math.round(region.count) : null;
        const label = seen ? `${REGION_LABELS[id]}，嚴重度 ${value}，範圍 ${REGION_SCALE.min} 到 ${REGION_SCALE.max}${count !== null ? `，約 ${count} 顆` : ""}` : `${REGION_LABELS[id]}，未辨識`;
        return <li key={id} tabIndex={0} aria-label={label} className={`${seen ? "" : styles.unseen} ${active === id ? styles.rowActive : ""}`}
          onMouseEnter={() => setActive(id)} onMouseLeave={() => setActive(null)} onFocus={() => setActive(id)} onBlur={() => setActive(null)}>
          <span className={styles.regionName}>{REGION_LABELS[id]}</span>
          {seen ? <>
            <span className={styles.bar} aria-hidden="true"><span style={{ width: percent(value!, REGION_SCALE.min, REGION_SCALE.max), background: regionColor(region) }} /></span>
            <span className={styles.value} aria-hidden="true">{value}</span>
            <span className={styles.count} aria-hidden="true">{count !== null ? `約 ${count} 顆` : ""}</span>
          </> : <span className={styles.unseenLabel} aria-hidden="true">未辨識</span>}
        </li>;
      })}
    </ul>
    <div className={styles.regionAxis} aria-hidden="true">
      <div className={styles.rangeEnds}><span>{REGION_SCALE.min}</span><span>{REGION_SCALE.max}</span></div>
    </div>
  </section>;
}

const MAP_VIEWBOX = mapViewBox();
const MAP_PATHS = meshPaths(mapPoint);

function MapModule({ regions, active }: { regions: Map<TwinRegionId, TwinRegion> } & Highlight) {
  return <section className={styles.module} aria-labelledby="msl-map-title">
    <h3 id="msl-map-title">臉部地圖</h3>
    <svg className={styles.map} viewBox={MAP_VIEWBOX} role="img" aria-label="臉部地圖">
      {MAP_PATHS.map(({ group, d }) => isFeature(group)
        ? <path key={group} d={d} className={`${styles.mapFeature} ${active ? styles.dim : ""}`} style={{ fill: FEATURE_COLORS[group] }} />
        : <path key={group} d={d} className={`${styles.mapRegion} ${groupClass(group, active)}`} style={{ fill: regionColor(regions.get(group)) }} />)}
    </svg>
    <div className={styles.legend}>
      <div className={styles.ramp}>
        <span className={styles.gradient} style={{ background: LEGEND_GRADIENT }} aria-hidden="true" />
        <div className={styles.rangeEnds}><span>{REGION_SCALE.min}</span><span>{REGION_SCALE.max}</span></div>
      </div>
      <span className={styles.swatch}><i style={{ background: UNSEEN_COLOR }} aria-hidden="true" />未辨識</span>
    </div>
  </section>;
}

export default function MslModules({ twin, preview, children }: { twin: Twin; preview: string; children?: ReactNode }) {
  const [active, setActive] = useState<TwinRegionId | null>(null);
  const regions = useMemo(() => new Map(twin.regions.map(region => [region.id, region])), [twin.regions]);
  return <section className={styles.card} aria-labelledby="msl-card-title">
    <div className={styles.cardTitle}>
      <h2 id="msl-card-title">03 <span>MSL 分區結果</span></h2>
      {twin.source === "demo" && <span className={styles.badge}>示範資料</span>}
    </div>
    {twin.status !== "ok" ? <p className={styles.state} role="status">{STATUS_TEXT[twin.status]}</p> :
      <div className={styles.grid}>
        <MeshModule twin={twin} preview={preview} regions={regions} active={active} />
        <ScoreModule twin={twin} active={active} setActive={setActive} />
        <MapModule regions={regions} active={active} />
      </div>}
    {children}
  </section>;
}
