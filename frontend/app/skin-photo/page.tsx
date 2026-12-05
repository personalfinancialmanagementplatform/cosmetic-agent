"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { API_ORIGIN } from "@/lib/api-origin";
import styles from "./SkinPhoto.module.css";
import { FaceGuide } from "./FaceGuide";
import { PhotoAnalysisResult, type Report } from "./PhotoAnalysisResult";

const labels: Record<string, string> = { acne_like_bumps: "痘痘樣突起", redness: "泛紅", dark_marks: "深色痕跡", flaking: "脫屑" };
const messages: Record<string, string> = {
  login_required: "請先登入 BLINK AI，再分析照片。", auth_unavailable: "暫時無法確認登入，請稍後再試。",
  rate_limited: "這一分鐘已分析多次，請稍候再試。", busy: "目前正在處理另一張照片，請稍後再試。",
  model_starting: "照片分析正在準備中，請稍後再試。", image_too_large: "照片太大，請選擇較小的檔案。",
  invalid_image: "無法讀取這張照片，請改用 JPG、PNG 或 WebP。",
  inference_unavailable: "照片分析暫時無法使用，你可以保留照片後再試。",
};

function CameraIcon() {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M8 6l1.5-2h5L16 6h3a2 2 0 012 2v11H3V8a2 2 0 012-2h3Z"/><circle cx="12" cy="12" r="4"/></svg>;
}

async function preparePhoto(file: File): Promise<{ image: string; preview: string }> {
  if (!file.type.startsWith("image/") || file.size > 12 * 1024 * 1024) throw new Error("請選擇 12 MB 以下的圖片。");
  const source = URL.createObjectURL(file);
  try {
    const image = new Image(); image.src = source;
    await image.decode();
    if (Math.min(image.naturalWidth, image.naturalHeight) < 224) throw new Error("照片太小，請選擇至少 224 × 224 像素的照片。");
    if (image.naturalWidth * image.naturalHeight > 25_000_000) throw new Error("照片解析度過高，請先選擇較小的照片。");
    const ratio = Math.min(1, 1280 / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.naturalWidth * ratio); canvas.height = Math.round(image.naturalHeight * ratio);
    const context = canvas.getContext("2d");
    if (!context) throw new Error("目前瀏覽器無法處理照片。");
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const preview = canvas.toDataURL("image/jpeg", .9);
    const encoded = preview.split(",")[1];
    if (!encoded || encoded.length > 4 * 1024 * 1024) throw new Error("照片仍太大，請改用較小的照片。");
    return { image: encoded, preview };
  } catch (error) {
    if (error instanceof Error && error.name !== "EncodingError") throw error;
    throw new Error("瀏覽器無法讀取這張照片，請改用 JPG 或 PNG。");
  } finally { URL.revokeObjectURL(source); }
}

export default function SkinPhotoPage() {
  const fileInput = useRef<HTMLInputElement>(null);
  const nativeCamera = useRef<HTMLInputElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const attempt = useRef(0);
  const request = useRef<AbortController | null>(null);
  const mounted = useRef(true);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraPending, setCameraPending] = useState(false);
  const [image, setImage] = useState("");
  const [preview, setPreview] = useState("");
  const [busy, setBusy] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [cameraMessage, setCameraMessage] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const [ready, setReady] = useState<boolean | null>(null);
  const [isExample, setIsExample] = useState(false);
  const [exampleFraming, setExampleFraming] = useState(false);

  function stopCamera() {
    attempt.current += 1;
    stream.current?.getTracks().forEach(track => track.stop()); stream.current = null;
    if (video.current) video.current.srcObject = null;
    setCameraOpen(false); setCameraPending(false);
  }

  useEffect(() => {
    mounted.current = true;
    const controller = new AbortController();
    void fetch(`${API_ORIGIN}/api/skin-photo`, {
      cache: "no-store", credentials: "include", signal: controller.signal,
    })
      .then(response => response.json()).then(result => { if (mounted.current) setReady(Boolean(result.ready)); })
      .catch(() => { if (mounted.current) setReady(false); });
    const hide = () => { if (document.hidden) stopCamera(); };
    document.addEventListener("visibilitychange", hide);
    return () => {
      mounted.current = false; controller.abort(); request.current?.abort(); attempt.current += 1;
      stream.current?.getTracks().forEach(track => track.stop()); stream.current = null;
      document.removeEventListener("visibilitychange", hide);
    };
  }, []);

  useEffect(() => {
    if (!cameraOpen || !video.current || !stream.current) return;
    video.current.srcObject = stream.current;
    void video.current.play().catch(() => { stopCamera(); setCameraMessage("無法顯示相機預覽，請改用選擇照片。"); });
  }, [cameraOpen]);

  async function openCamera() {
    setError(""); setCameraMessage(""); setReport(null); setExampleFraming(false);
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setCameraMessage("這個網址無法開啟網頁相機。請使用 HTTPS 或這台電腦的 localhost 網址；也可以直接選擇照片。"); return;
    }
    stopCamera(); const token = ++attempt.current; setCameraPending(true);
    setCameraMessage("請在瀏覽器提示中選擇允許相機。只會開啟預覽，按下分析前不會傳送照片。");
    try {
      const media = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 1024 }, height: { ideal: 1024 } }, audio: false });
      if (!mounted.current || token !== attempt.current) { media.getTracks().forEach(track => track.stop()); return; }
      stream.current = media; setCameraOpen(true); setCameraPending(false); setCameraMessage("");
    } catch (reason) {
      if (!mounted.current || token !== attempt.current) return;
      setCameraPending(false);
      const name = reason instanceof Error ? reason.name : "";
      setCameraMessage(name === "NotAllowedError" ? "尚未取得相機權限。請在網址列的網站設定允許相機；若系統也封鎖瀏覽器，需在系統相機設定開啟。你仍可選擇照片。" :
        name === "NotFoundError" ? "目前沒有找到相機，請改用選擇照片。" :
        name === "NotReadableError" ? "相機可能正被其他程式使用，請關閉後重試，或改用選擇照片。" : "無法開啟相機，請重試或選擇照片。");
    }
  }

  async function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]; event.target.value = "";
    if (!file) return;
    stopCamera(); setError(""); setReport(null); setPreparing(true); setCameraMessage(""); setIsExample(false); setExampleFraming(false); setNote("");
    try {
      const result = await preparePhoto(file);
      if (mounted.current) { setImage(result.image); setPreview(result.preview); }
    } catch (reason) { setError(reason instanceof Error ? reason.message : "無法讀取照片。"); }
    finally { if (mounted.current) setPreparing(false); }
  }

  async function loadExample() {
    if (busy || preparing) return;
    stopCamera(); setError(""); setReport(null); setCameraMessage(""); setPreparing(true); setNote("");
    try {
      const response = await fetch("/images/skin-photo-example.png");
      if (!response.ok) throw new Error("範例照片暫時無法讀取，請選擇照片。");
      const blob = await response.blob();
      const photo = await preparePhoto(new File([blob], "skin-photo-example.png", { type: "image/png" }));
      if (mounted.current) { setImage(photo.image); setPreview(photo.preview); setIsExample(true); setExampleFraming(true); }
    } catch (reason) { if (mounted.current) setError(reason instanceof Error ? reason.message : "無法讀取範例照片。"); }
    finally { if (mounted.current) setPreparing(false); }
  }

  async function takePhoto() {
    const current = video.current;
    if (!current?.videoWidth) { setCameraMessage("相機還在準備，請稍候。"); return; }
    const aspect = 3 / 4;
    let sourceWidth = current.videoWidth, sourceHeight = current.videoHeight;
    if (sourceWidth / sourceHeight > aspect) sourceWidth = sourceHeight * aspect;
    else sourceHeight = sourceWidth / aspect;
    const canvas = document.createElement("canvas"); canvas.width = Math.round(sourceWidth); canvas.height = Math.round(sourceHeight);
    const context = canvas.getContext("2d"); if (!context) return;
    context.translate(canvas.width, 0); context.scale(-1, 1);
    context.drawImage(current, (current.videoWidth - sourceWidth) / 2, (current.videoHeight - sourceHeight) / 2,
      sourceWidth, sourceHeight, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, "image/jpeg", .92));
    stopCamera(); setIsExample(false); setExampleFraming(false); setNote("");
    if (!blob) { setError("拍攝未完成，請再試一次。"); return; }
    try { const photo = await preparePhoto(new File([blob], "camera.jpg", { type: "image/jpeg" })); setImage(photo.image); setPreview(photo.preview); setReport(null); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "無法處理照片。"); }
  }

  async function analyze() {
    if (busy || !image) return;
    stopCamera(); setBusy(true); setError(""); setReport(null);
    const controller = new AbortController(); request.current = controller;
    const timer = window.setTimeout(() => controller.abort(), 95000);
    try {
      const response = await fetch(`${API_ORIGIN}/api/skin-photo`, {
        method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image_base64: image, note }), signal: controller.signal,
      });
      const result = await response.json();
      const errorCode = result.error || result.detail?.code;
      if (!response.ok) throw new Error(messages[errorCode] || "這次分析未完成，請稍後再試。");
      if (mounted.current) { setReport(result as Report); setReady(true); window.scrollTo({ top: 0 }); }
    } catch (reason) {
      if (mounted.current) setError(reason instanceof Error && reason.name === "AbortError" ? "分析等待較久，已停止等待；請稍後再試。" : reason instanceof Error ? reason.message : "這次分析未完成。");
    } finally { window.clearTimeout(timer); if (mounted.current) setBusy(false); request.current = null; }
  }

  function clearPhoto() { stopCamera(); setImage(""); setPreview(""); setReport(null); setError(""); setCameraMessage(""); setIsExample(false); setExampleFraming(false); setNote(""); }

  function retake() {
    setReport(null); setError("");
    if (isExample && image) setExampleFraming(true);
    else void openCamera();
    window.scrollTo({ top: 0 });
  }


  return <div className={`${styles.page} skin-photo-page ${report ? styles.hasReport : ""} ${busy ? styles.isAnalyzing : ""} ${cameraOpen || exampleFraming ? styles.isFraming : ""}`}>
    <Link className={styles.back} href="/skin-report">← 返回膚況日記</Link>
    <header className={styles.heading}>
      <h1>照片膚況分析</h1></header>
    <div className={styles.columns}>
      <section className={`${styles.card} ${styles.captureCard}`} aria-label="提供膚況照片">
        <div className={styles.cardTitle}><h2>01 <span>提供照片</span></h2><span className={styles.status}>{ready === null ? "確認服務中" : ready ? "" : "服務準備中"}</span></div>
        <input ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp" onChange={chooseFile} hidden aria-label="選擇膚況照片檔案" />
        <input ref={nativeCamera} type="file" accept="image/*" capture="user" onChange={chooseFile} hidden aria-label="手機相機照片檔案" />
        {cameraOpen ? <div className={styles.camera}>
          <div className={styles.cameraStage}>
            <video ref={video} autoPlay playsInline muted aria-label="相機預覽" />
            <span className={styles.sourceBadge}>即時相機</span><FaceGuide />
          </div>
          <div className={styles.cameraActions}><button className={styles.shutter} aria-label="拍下這張" type="button" onClick={() => void takePhoto()}><span /></button><button className={styles.closeCamera} type="button" onClick={stopCamera}>關閉相機</button></div>
        </div> : exampleFraming ? <div className={styles.camera}>
          <div className={styles.cameraStage} aria-label="範例照片取景">
            <img src={preview} alt="用於示範取景與分析的虛構人物照片" />
            <span className={styles.sourceBadge}>範例照片</span><FaceGuide />
          </div>
          <div className={styles.exampleActions}><button className={styles.primary} type="button" onClick={() => setExampleFraming(false)}>使用這張照片</button><button className={styles.textButton} type="button" onClick={clearPhoto}>取消</button></div>
        </div> : preview ? <div className={styles.preview}><div className={styles.previewImage}><img src={preview} alt="本次準備分析的膚況照片" />
          {report?.detector?.candidates.map((candidate,index) => { const [x1,y1,x2,y2]=candidate.box_percent; return <span className={styles.detectorBox} key={`${x1}-${y1}-${index}`} style={{left:`${x1}%`,top:`${y1}%`,width:`${Math.max(0,x2-x1)}%`,height:`${Math.max(0,y2-y1)}%`}}><b>{index+1}</b></span>; })}</div>
          <span>{isExample ? "範例照片" : "本次照片"}・確認後再開始分析</span></div> :
          <div className={styles.empty}><CameraIcon/><strong>拍攝一張正面照片</strong><p>均勻光線，關閉美肌與濾鏡。</p></div>}
        <details className={styles.privacyNotice}><summary>照片與隱私</summary><p>原始照片僅用於本次偵測，處理完成即刪除；不寫入資料庫，也不作模型訓練。</p></details>
        {!cameraOpen && !exampleFraming && <div className={styles.actions}><button className={styles.primary} type="button" disabled={busy || preparing || cameraPending} onClick={() => fileInput.current?.click()}>選擇照片</button>
          <button className={styles.secondary} type="button" disabled={busy || preparing || cameraPending} onClick={() => void openCamera()}><CameraIcon/>開啟相機</button></div>}
        {!image && !cameraOpen && <button className={styles.sample} type="button" disabled={busy || preparing || cameraPending} onClick={() => void loadExample()}>使用範例照片<span aria-hidden="true">→</span></button>}
        {cameraPending && <button className={styles.textButton} type="button" onClick={stopCamera}>取消等候相機權限</button>}
        {cameraMessage && <div className={styles.notice} role="status"><p>{cameraMessage}</p><button className={styles.textButton} type="button" disabled={busy} onClick={() => nativeCamera.current?.click()}>使用手機相機或選取照片</button></div>}
        {preparing && <p role="status">正在處理照片…</p>}
        {image && !cameraOpen && !exampleFraming && <div className={styles.analyzeForm}>
          <details className={styles.optionalNote}><summary>補充感受（選填）</summary><label htmlFor="photo-note" className={styles.noteLabel}>補充說明</label><textarea id="photo-note" maxLength={500} disabled={busy} value={note} onChange={event => setNote(event.target.value)} placeholder="例如：洗臉後有緊繃感，已持續三天。" /></details>
          <button className={styles.primary} disabled={busy} type="button" onClick={() => void analyze()}>{busy ? "正在分析…" : "開始分析"}</button>
          <div className={styles.photoOptions}><button className={styles.textButton} disabled={busy} type="button" onClick={retake}>{isExample ? "返回取景" : "重新拍攝"}</button><button className={styles.textButton} disabled={busy} type="button" onClick={clearPhoto}>移除照片</button></div>
        </div>}
      </section>
      <section className={`${styles.card} ${styles.resultCard}`} aria-label="照片分析結果" aria-live="polite" aria-busy={busy}>
        <div className={styles.cardTitle}><h2>02 <span>分析結果</span></h2></div>
        {error ? <div className={styles.error} role="alert"><strong>這次尚未完成</strong><p>{error}</p>{error.includes("登入") && <Link href="/login?next=%2Fskin-photo">前往登入 →</Link>}</div> : busy ?
          <div className={styles.wait}><span className={styles.pulse}/><h3>正在分析照片</h3><p>正在整理可見特徵與照片限制，請稍候。</p></div> : !report ?
          <div className={styles.explain}><h3>可辨識特徵</h3><div className={styles.tags}>{Object.values(labels).map(label => <span key={label}>{label}</span>)}</div><p>影像觀察僅供紀錄參考，不代表醫療診斷。</p></div> :
          <PhotoAnalysisResult report={report} preview={preview} isExample={isExample} onRetake={retake} onReselect={() => fileInput.current?.click()} />}
      </section>
    </div>
  </div>;
}
