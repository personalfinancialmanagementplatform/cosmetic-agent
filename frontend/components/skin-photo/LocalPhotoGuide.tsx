"use client";

import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { buildFaceRegions, type FaceRegionsResult } from "@/lib/face-regions";
import { analyzePhotoCaptureQuality, type PhotoCaptureQuality } from "@/lib/photo-capture-quality";
import { FaceGuideClient } from "./faceGuideClient";
import styles from "./LocalPhotoGuide.module.css";

export type PhotoFaceCheck = { sourceKey: string; status: "checking" | "not_multiple" | "multiple" | "unavailable"; qualityNeedsReview?: boolean; fullFaceSuggested?: boolean };

type Media = HTMLVideoElement | HTMLImageElement;
type Props = { children: ReactNode; mediaRef: RefObject<Media | null>; sourceKey: string; kind: "video" | "image"; mirrored?: boolean; localizationBlocked?: boolean; onFaceCheck?: (check: PhotoFaceCheck) => void };

export default function LocalPhotoGuide({ children, mediaRef, sourceKey, kind, mirrored = false, localizationBlocked = false, onFaceCheck }: Props) {
  const [enabledFor, setEnabledFor] = useState<string | null>(null);
  const enabled = enabledFor === sourceKey && !localizationBlocked;
  const [quality, setQuality] = useState<PhotoCaptureQuality | null>(null);
  const [geometry, setGeometry] = useState<FaceRegionsResult | null>(null);
  const [dimensions, setDimensions] = useState({ width: 1, height: 1 });
  const [status, setStatus] = useState<"loading" | "ready" | "unavailable" | "disabled">("loading");
  const qualityKey = useRef("");

  useEffect(() => {
    let disposed = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let client: FaceGuideClient | null = null;
    let workerFailed = false;
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d", { willReadFrequently: true });
    setGeometry(null); setQuality(null); qualityKey.current = "";
    const checkFaces = kind === "image" && Boolean(onFaceCheck);
    const detectFaces = enabled || checkFaces;
    const publishFaceCheck = (status: PhotoFaceCheck["status"], qualityNeedsReview = false, fullFaceSuggested = false) => {
      if (!disposed && checkFaces) onFaceCheck?.({ sourceKey, status, qualityNeedsReview, fullFaceSuggested });
    };
    publishFaceCheck("checking");
    setStatus(detectFaces ? "loading" : "disabled");
    if (detectFaces && typeof Worker !== "undefined" && typeof OffscreenCanvas !== "undefined" && typeof createImageBitmap === "function") {
      try { client = new FaceGuideClient(new Worker("/face-capture-v1/face-landmarker-worker.js")); }
      catch { workerFailed = true; setStatus("unavailable"); }
    } else if (detectFaces) { workerFailed = true; setStatus("unavailable"); }
    if (workerFailed || !context) publishFaceCheck("unavailable");

    const schedule = () => { if (!disposed && kind === "video") timer = setTimeout(sample, 400); };
    async function sample() {
      if (disposed || !context) return;
      const media = mediaRef.current;
      const width = media instanceof HTMLVideoElement ? media.videoWidth : media?.naturalWidth;
      const height = media instanceof HTMLVideoElement ? media.videoHeight : media?.naturalHeight;
      if (!media || !width || !height || (media instanceof HTMLVideoElement && media.readyState < 2)) {
        if (!disposed) timer = setTimeout(sample, 400);
        return;
      }
      if (document.hidden) { timer = setTimeout(sample, 400); return; }
      const ratio = Math.min(1, 320 / Math.max(width, height));
      canvas.width = Math.max(3, Math.round(width * ratio)); canvas.height = Math.max(3, Math.round(height * ratio));
      try {
        context.drawImage(media, 0, 0, canvas.width, canvas.height);
        const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
        const initial = analyzePhotoCaptureQuality(pixels);
        const publishQuality = (next: PhotoCaptureQuality) => {
          const key = JSON.stringify([next.valid, next.exposure, next.blurHint, next.region, next.hints]);
          if (!disposed && key !== qualityKey.current) { qualityKey.current = key; setQuality(next); }
        };
        if (!qualityKey.current) publishQuality(initial);
        let face: FaceRegionsResult | null = null;
        let faceCount = 0;
        let faceStatus: PhotoFaceCheck["status"] | null = null;
        if (client && !workerFailed) {
          const bitmap = await createImageBitmap(canvas);
          if (disposed) { bitmap.close(); return; }
          try {
            const result = await client.analyze(bitmap);
            if (disposed) return;
            faceCount = result.faces.length;
            faceStatus = result.faces.length > 1 ? "multiple" : "not_multiple";
            face = buildFaceRegions(result.faces[0], { faceCount: result.faces.length, imageWidth: width, imageHeight: height });
            setStatus("ready");
          } catch {
            if (disposed) return;
            faceStatus = null; workerFailed = true; client.dispose(); setStatus("unavailable"); publishFaceCheck("unavailable");
          }
        }
        const next = (enabled || checkFaces) && face?.reliable ? analyzePhotoCaptureQuality(pixels, face.facePolygon) : initial;
        if (disposed) return;
        // Avoid feeding per-frame pixels/landmarks into the parent page's state.
        publishQuality(next);
        // A framing suggestion, not proof that every skin area is unobstructed.
        const fullFaceSuggested = faceCount === 1 && faceStatus === "not_multiple" && face?.reliable === true &&
          !localizationBlocked && !next.reviewSuggested && face.facePolygon.length >= 3 &&
          face.facePolygon.every(point => point.x > 0.03 && point.x < 0.97 && point.y > 0.03 && point.y < 0.97);
        if (faceStatus) publishFaceCheck(faceStatus, next.reviewSuggested, fullFaceSuggested);
        setDimensions(current => current.width === width && current.height === height ? current : { width, height });
        setGeometry(face);
      } catch {
        if (!disposed) { setStatus("unavailable"); setGeometry(null); publishFaceCheck("unavailable"); }
      }
      schedule();
    }
    timer = setTimeout(sample, 0);
    return () => { disposed = true; if (timer !== null) clearTimeout(timer); client?.dispose(); canvas.width = 0; canvas.height = 0; };
  }, [sourceKey, kind, mediaRef, enabled, localizationBlocked, onFaceCheck]);

  const hints = [...(quality?.hints || []), ...(enabled && geometry ? geometry.hints : [])];
  const summary = geometry?.reasons.includes("multiple_faces") ? "畫面有多張臉，請改用單人照片。" : !quality ? "正在檢查畫面…" : quality.hints.length ? "可以再調整拍攝條件" : "未發現明顯警訊，仍請確認部位看得清楚";
  return <>
    <div className={styles.stage}>
      {children}
      {enabled && geometry?.reliable && <svg className={`${styles.overlay} ${mirrored ? styles.mirrored : ""}`} viewBox={`0 0 ${dimensions.width} ${dimensions.height}`} preserveAspectRatio="xMidYMid meet" role="img" aria-label="依這張臉的定位點繪製的粗略部位，並非病灶位置">
        {geometry.regions.map(region => <polygon key={region.id} points={region.polygon.map(point => `${point.x * dimensions.width},${point.y * dimensions.height}`).join(" ")}><title>{region.label}（粗略部位）</title></polygon>)}
      </svg>}
    </div>
    <div className={styles.guide}>
      <label className={styles.toggle}><input type="checkbox" checked={enabled} disabled={localizationBlocked} onChange={event => setEnabledFor(event.target.checked ? sourceKey : null)} />眼鼻輪廓清楚可見，顯示部位參考</label>
      {localizationBlocked ? <p>此公開例圖有遮擋，部位定位不適用；仍可分析可見皮膚。</p> : <p>只在眼鼻輪廓完整、沒有遮擋時啟用。此功能不能自動確認遮擋，近照不必開啟定位。</p>}
      <p className={styles.summary} role="status">{summary}</p>
      <p>沒有提示不代表沒有遮擋、光線充足或對焦清楚；看不清時請調整後重拍。</p>
      {hints.length > 0 && <ul>{Array.from(new Map(hints.map(hint => [hint.code, hint])).values()).map(hint => <li key={hint.code}>{hint.message}</li>)}</ul>}
      {enabled && status === "loading" && <p>正在載入本機部位定位…</p>}
      {enabled && status === "unavailable" && <p>目前無法提供個人部位定位；仍可使用清楚的近照分析。</p>}
      {enabled && geometry?.reliable && <div className={styles.legend}>{geometry.regions.map(region => <span key={region.id}>{region.label}</span>)}</div>}
      <p className={styles.limit}>光線／清晰度提示與2D部位定位只在此瀏覽器處理，不會自動上傳。區域僅供拍攝參考，不能測量真實凹陷深度或標定痘點。</p>
    </div>
  </>;
}
