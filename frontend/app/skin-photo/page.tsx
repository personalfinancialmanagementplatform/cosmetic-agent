"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import styles from "./SkinPhoto.module.css";
import { orientPreparedPhoto } from "./photoOrientation";
import { FaceGuide } from "./FaceGuide";
import { PhotoAnalysisResult, PhotoRecordLink, type Report } from "./PhotoAnalysisResult";
import { classifyPhotoAvailability, createPhotoAvailabilityMonitor, type PhotoAvailability } from "./photoAvailability";
import { API_ORIGIN } from "@/lib/api-origin";
import LocalPhotoGuide, { type PhotoFaceCheck } from "@/components/skin-photo/LocalPhotoGuide";
import PublicPhotoExamples from "@/components/skin-photo/PublicPhotoExamples";
import PhotoModelMetrics from "@/components/skin-photo/PhotoModelMetrics";
import MslModules from "@/components/skin-photo/msl/MslModules";

const labels: Record<string, string> = { acne_like_bumps: "痘痘樣突起", redness: "泛紅", dark_marks: "深色痕跡", flaking: "脫屑" };
const messages: Record<string, string> = {
  login_required: "請先登入 BLINK AI，再分析照片。", auth_unavailable: "暫時無法確認登入，請稍後再試。",
  origin_not_allowed: "網站來源未獲照片服務允許，請由正式 BLINK AI 網站操作；若仍出現，需修正網站串接設定。",
  access_denied: "這次照片分析請求被拒絕，請確認網站與帳號權限。",
  rate_limited: "這一分鐘已分析多次，請稍候再試。", busy: "目前正在處理另一張照片，請稍後再試。",
  model_starting: "照片分析正在準備中，請稍後再試。", image_too_large: "照片太大，請選擇較小的檔案。",
  invalid_image: "無法讀取這張照片，請改用 JPG、PNG 或 WebP。",
  inference_unavailable: "照片分析暫時無法使用，你可以保留照片後再試。",
};
const photoApiUrl = `${API_ORIGIN}/api/skin-photo`;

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
  const transferring = useRef(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const nativeCamera = useRef<HTMLInputElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const previewImage = useRef<HTMLImageElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const attempt = useRef(0);
  const preparationAttempt = useRef(0);
  const request = useRef<AbortController | null>(null);
  const availabilityMonitor = useRef<ReturnType<typeof createPhotoAvailabilityMonitor> | null>(null);
  const mounted = useRef(true);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraPending, setCameraPending] = useState(false);
  const [cameraFlipped, setCameraFlipped] = useState(false);
  const [photoFlipped, setPhotoFlipped] = useState(false);
  const originalPhoto = useRef("");
  const [image, setImage] = useState("");
  const [preview, setPreview] = useState("");
  const [faceCheck, setFaceCheck] = useState<PhotoFaceCheck | null>(null);
  const photoCheckKey = `${preparationAttempt.current}:${preview}`;
  const faceCheckBlocked = faceCheck?.sourceKey !== photoCheckKey || faceCheck.status !== "not_multiple";
  const [qualityReviewedFor, setQualityReviewedFor] = useState<string | null>(null);
  const qualityReviewBlocked = faceCheck?.sourceKey === photoCheckKey && faceCheck.qualityNeedsReview === true && qualityReviewedFor !== photoCheckKey;
  const [fullFaceFor, setFullFaceFor] = useState<string | null>(null);
  const [partialFaceFor, setPartialFaceFor] = useState<string | null>(null);
  const [isSample, setIsSample] = useState(false);
  const [isExample, setIsExample] = useState(false);
  const [exampleFraming, setExampleFraming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [preparingPhoto, setPreparing] = useState(false);
  const [exampleLoading, setExampleLoading] = useState(false);
  const preparing = preparingPhoto || exampleLoading;
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [cameraMessage, setCameraMessage] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const [availability, setAvailability] = useState<PhotoAvailability>({ status: "unknown", checking: true });
  const canAnalyze = availability.status === "ready" && !availability.checking;
  const [fillLight, setFillLight] = useState(false);
  const [fillIntensity, setFillIntensity] = useState(75);
  const [localizationBlocked, setLocalizationBlocked] = useState(false);
  const fullFaceConfirmed = !localizationBlocked && (fullFaceFor === preview ||
    (faceCheck?.sourceKey === photoCheckKey && faceCheck.status === "not_multiple" &&
      faceCheck.fullFaceSuggested === true && partialFaceFor !== photoCheckKey));

  function stopCamera() {
    attempt.current += 1;
    stream.current?.getTracks().forEach(track => track.stop()); stream.current = null;
    if (video.current) video.current.srcObject = null;
    setCameraOpen(false); setCameraPending(false); setFillLight(false);
  }

  useEffect(() => {
    mounted.current = true;
    const monitor = createPhotoAvailabilityMonitor(state => { if (mounted.current) setAvailability(state); }, {
      fetcher: signal => fetch(photoApiUrl, { cache: "no-store", credentials: "include", signal }),
    });
    availabilityMonitor.current = monitor;
    void monitor.check();
    const hide = () => { if (document.hidden) { monitor.pause(); stopCamera(); } else void monitor.check(); };
    const offline = () => { monitor.setStatus("unavailable"); request.current?.abort(); };
    const online = () => { void monitor.check(); };
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("offline", offline); window.addEventListener("online", online);
    return () => {
      mounted.current = false; monitor.dispose(); availabilityMonitor.current = null; request.current?.abort(); attempt.current += 1; preparationAttempt.current += 1;
      stream.current?.getTracks().forEach(track => track.stop()); stream.current = null;
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("offline", offline); window.removeEventListener("online", online);
    };
  }, []);

  useEffect(() => {
    if (!cameraOpen || !video.current || !stream.current) return;
    video.current.srcObject = stream.current;
    void video.current.play().catch(() => { stopCamera(); setCameraMessage("無法顯示相機預覽，請改用選擇照片。"); });
  }, [cameraOpen]);

  useEffect(() => { if (exampleLoading) stopCamera(); }, [exampleLoading]);

  async function openCamera() {
    if (busy || preparing) return;
    setError(""); setCameraMessage("");
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setCameraMessage("這個網址無法開啟網頁相機。請使用 HTTPS 或這台電腦的 localhost 網址；也可以直接選擇照片。"); return;
    }
    stopCamera(); setCameraFlipped(false); const token = ++attempt.current; setCameraPending(true);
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

  async function handlePreparedFile(file: File, context?: { localizationBlocked?: boolean; flipHorizontally?: boolean }) {
    const token = ++preparationAttempt.current;
    stopCamera(); setError(""); setReport(null); setPreparing(true);
    try {
      const original = await preparePhoto(file);
      const flipped = context?.flipHorizontally === true;
      const result = await orientPreparedPhoto(original.preview, flipped);
      if (mounted.current && token === preparationAttempt.current) { originalPhoto.current = original.preview; setPhotoFlipped(flipped); setFullFaceFor(null); setImage(result.image); setPreview(result.preview); setIsSample(false); setIsExample(false); setExampleFraming(false); setLocalizationBlocked(Boolean(context?.localizationBlocked)); }
    } catch (reason) { if (mounted.current && token === preparationAttempt.current) setError(reason instanceof Error ? reason.message : "無法讀取照片。"); }
    finally { if (mounted.current && token === preparationAttempt.current) setPreparing(false); }
  }

  async function loadExample() {
    if (busy || preparing || cameraPending) return;
    const token = ++preparationAttempt.current;
    stopCamera();
    setPreparing(true);
    setError("");
    try {
      const response = await fetch("/images/skin-photo-example.png", {
        signal: AbortSignal.timeout(10_000),
      });
      if (!response.ok) throw new Error("無法讀取範例照片。");
      const file = new File([await response.blob()], "skin-photo-example.png", { type: "image/png" });
      const result = await preparePhoto(file);
      if (!mounted.current || token !== preparationAttempt.current) return;
      originalPhoto.current = result.preview; setPhotoFlipped(false);
      setFullFaceFor(null); setImage(result.image);
      setPreview(result.preview);
      setNote("");
      setReport(null);
      setIsSample(false);
      setIsExample(true);
      setExampleFraming(true);
      setLocalizationBlocked(true);
    } catch (reason) {
      if (mounted.current && token === preparationAttempt.current) {
        setError(reason instanceof Error ? reason.message : "無法讀取範例照片。");
      }
    } finally {
      if (mounted.current && token === preparationAttempt.current) setPreparing(false);
    }
  }

  async function changePhotoOrientation(flipped: boolean) {
    if (busy || preparing || cameraPending || !originalPhoto.current) return;
    const token = ++preparationAttempt.current;
    setPreparing(true); setError("");
    try {
      const result = await orientPreparedPhoto(originalPhoto.current, flipped);
      if (!mounted.current || token !== preparationAttempt.current) return;
      setImage(result.image); setPreview(result.preview); setPhotoFlipped(flipped);
      setReport(null); setFullFaceFor(null); setPartialFaceFor(null); setQualityReviewedFor(null);
    } catch (reason) {
      if (mounted.current && token === preparationAttempt.current) setError(reason instanceof Error ? reason.message : "無法調整照片方向。");
    } finally {
      if (mounted.current && token === preparationAttempt.current) setPreparing(false);
    }
  }

  async function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]; event.target.value = "";
    if (busy || preparing) return;
    if (file) await handlePreparedFile(file);
  }

  async function takePhoto() {
    if (busy || preparing) return;
    const current = video.current;
    if (!current?.videoWidth) { setCameraMessage("相機還在準備，請稍候。"); return; }
    const token = attempt.current;
    const canvas = document.createElement("canvas"); canvas.width = current.videoWidth; canvas.height = current.videoHeight;
    const context = canvas.getContext("2d"); if (!context) return;
    // Capture the original frame; apply the selected orientation once during preparation.
    context.drawImage(current, 0, 0);
    const blob = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, "image/jpeg", .92));
    if (!mounted.current || token !== attempt.current) return;
    if (!blob) { setError("拍攝未完成，請再試一次。"); return; }
    await handlePreparedFile(new File([blob], "camera.jpg", { type: "image/jpeg" }), { flipHorizontally: cameraFlipped });
  }

  async function analyze(sample = false) {
    if (busy || preparing || !canAnalyze || request.current || (!sample && (!image || faceCheckBlocked || qualityReviewBlocked || cameraOpen || exampleFraming))) return;
    const controller = new AbortController(); request.current = controller;
    setBusy(true); setError("");
    let timer: number | undefined;
    try {
      // Recheck before sending pixels: the tunnel may have disappeared since page load.
      const health = await availabilityMonitor.current?.check();
      if (!mounted.current || controller.signal.aborted || health?.status !== "ready") return;
      stopCamera(); setReport(null);
      if (sample) { setPreview("/skin-photo-demo.jpg"); setFullFaceFor(null); setImage(""); setIsSample(true); setIsExample(false); setLocalizationBlocked(true); }
      timer = window.setTimeout(() => controller.abort(), 95000);
      const response = await fetch(photoApiUrl, { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(sample ? { sample: true } : { image_base64: image, note, localization_blocked: localizationBlocked, full_face_confirmed: fullFaceConfirmed }), signal: controller.signal });
      const result = await response.json().catch(() => null);
      if (!response.ok) {
        const failureStatus = classifyPhotoAvailability(response.status, result);
        if (failureStatus !== "unavailable" || response.status >= 500 || result?.error === "inference_unavailable" || result?.error === "model_starting") availabilityMonitor.current?.setStatus(failureStatus);
        throw new Error(messages[result?.error] || (response.status === 401 ? messages.login_required : response.status === 403 ? messages.access_denied : "這次分析未完成，請稍後再試。"));
      }
      if (!result || typeof result !== "object") { availabilityMonitor.current?.setStatus("unavailable"); throw new Error("照片分析連線未完成，請確認連線後再試。"); }
      if (mounted.current) { setReport(result as Report); availabilityMonitor.current?.setStatus("ready"); }
    } catch (reason) {
      if (mounted.current) {
        if (reason instanceof TypeError || (reason instanceof Error && reason.name === "AbortError")) availabilityMonitor.current?.setStatus("unavailable");
        setError(reason instanceof Error && reason.name === "AbortError" ? navigator.onLine === false ? "裝置目前已離線；照片仍保留，請先確認前一筆分析已結束再送出。" : "已停止等待，但伺服器可能仍在處理。照片仍保留，請等待狀態確認，不要連續重送。" : reason instanceof TypeError ? messages.inference_unavailable : reason instanceof Error ? reason.message : "這次分析未完成。");
      }
    } finally { if (timer !== undefined) window.clearTimeout(timer); if (mounted.current) setBusy(false); if (request.current === controller) request.current = null; }
  }

  function clearPhoto() { if (busy || preparing) return; preparationAttempt.current += 1; originalPhoto.current = ""; setPhotoFlipped(false); stopCamera(); setPreparing(false); setFullFaceFor(null); setImage(""); setPreview(""); setReport(null); setError(""); setIsSample(false); setIsExample(false); setExampleFraming(false); setLocalizationBlocked(false); }

  function retake() {
    if (busy || preparing) return;
    if (isExample) {
      setReport(null);
      setExampleFraming(true);
    } else {
      void openCamera();
    }
  }
  const availabilityLabel = availability.checking ? "確認連線中" : availability.status === "ready" ? "可開始分析" : availability.status === "busy" ? "分析服務忙碌中" : availability.status === "login_required" ? "請先登入" : availability.status === "auth_unavailable" ? "登入狀態待確認" : availability.status === "origin_not_allowed" ? "網站串接待修正" : availability.status === "access_denied" ? "請求未獲允許" : "分析暫不可用";

  const recordAction = report && <PhotoRecordLink report={report} isExample={isExample || isSample} transferring={transferring} />;
  return <div className={`${styles.page} skin-photo-page`}>
    <Link className={styles.back} href="/skin-report">← 返回膚況日記</Link>
    <header className={styles.heading}><h1>照片膚況分析</h1></header>
    <div className={styles.columns}>
      <section className={styles.card} aria-label="提供膚況照片">
        <div className={styles.cardTitle}><h2>01 <span>提供照片</span></h2><span className={styles.status}>{availabilityLabel}</span></div>
        {availability.status !== "ready" && <div className={styles.availability} role="status">
          <p>{availability.checking ? "正在確認照片分析連線，尚未傳送任何照片。" : availability.status === "busy" ? "分析服務仍在處理照片，暫不接受新的分析。照片與備註會保留，狀態恢復後也不會自動送出。" : availability.status === "origin_not_allowed" ? messages.origin_not_allowed : availability.status === "access_denied" ? messages.access_denied : availability.status === "login_required" ? "請先登入再送出照片。已選照片與備註會留在這個頁面。" : availability.status === "auth_unavailable" ? "暫時無法確認登入狀態；這不代表照片模型故障。請稍後重試。" : availability.status === "unknown" ? "分析連線尚未確認。你可以先選圖與檢查拍攝條件，確認連線後再分析。" : "目前無法連上照片分析。你可以先選圖、檢查光線與部位；照片和備註會留在這個頁面，恢復後再按分析。"}</p>
          {availability.status === "login_required" && <Link href="/login?next=%2Fskin-photo" target="_blank" rel="noopener noreferrer">另開分頁登入 →</Link>}
          <button className={styles.textButton} type="button" disabled={availability.checking || busy} onClick={() => void availabilityMonitor.current?.check()}>重新確認連線</button>
        </div>}
        <input ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp" onChange={chooseFile} hidden aria-label="選擇膚況照片檔案" />
        <input ref={nativeCamera} type="file" accept="image/*" capture="user" onChange={chooseFile} hidden aria-label="手機相機照片檔案" />
        {cameraOpen ? <div className={styles.camera}>
          <div className={`${styles.fillLightFrame} ${fillLight ? styles.fillLightOn : ""}`} style={fillLight ? { backgroundColor: `rgb(${Math.round(fillIntensity * 2.55)},${Math.round(fillIntensity * 2.55)},${Math.round(fillIntensity * 2.55)})` } : undefined}>
            <LocalPhotoGuide mediaRef={video} kind="video" sourceKey="camera" mirrored={cameraFlipped}>
              <video ref={video} autoPlay playsInline muted aria-label="相機預覽" style={{ transform: cameraFlipped ? "scaleX(-1)" : "none" }} />
            </LocalPhotoGuide>
          </div>
          <div className={styles.orientationControl}>
            <label><input type="checkbox" checked={cameraFlipped} disabled={busy || preparing} onChange={event => setCameraFlipped(event.target.checked)} />左右翻轉（鏡像）</label>
            <p>預設不翻轉；若畫面方向相反可勾選，拍下的照片會與預覽一致。</p>
          </div>
          <div className={styles.lightControls}><label><input type="checkbox" checked={fillLight} onChange={event => setFillLight(event.target.checked)} />螢幕補光</label>
            {fillLight && <label htmlFor="photo-fill-intensity">面板強度<input id="photo-fill-intensity" type="range" min="30" max="100" value={fillIntensity} onChange={event => setFillIntensity(Number(event.target.value))} /><span>{fillIntensity}%</span></label>}
            <p>只讓預覽外圍的螢幕面板變亮，無法控制裝置硬體亮度。拍攝不套用美白、銳化或對比增強。</p></div>
          <div className={styles.cameraActions}><button type="button" disabled={busy || preparing} onClick={() => void takePhoto()}>拍下這張</button><button type="button" onClick={stopCamera}>關閉相機</button></div>
        </div> : exampleFraming ? <div className={styles.camera}>
          <div className={styles.cameraStage} aria-label="範例照片取景">
            <img src={preview} alt="用於示範取景與分析的虛構人物照片" />
            <span className={styles.sourceBadge}>範例照片</span>
            <FaceGuide />
          </div>
          <div className={styles.exampleActions}>
            <button className={styles.primary} type="button" onClick={() => setExampleFraming(false)}>使用這張照片</button>
            <button className={styles.textButton} type="button" onClick={clearPhoto}>取消</button>
          </div>
        </div> : preview ? <div className={styles.preview}><LocalPhotoGuide mediaRef={previewImage} kind="image" sourceKey={photoCheckKey} localizationBlocked={localizationBlocked} onFaceCheck={setFaceCheck}>
          <img ref={previewImage} src={preview} alt={isExample ? "本次準備分析的虛構人物範例照片" : isSample ? "公開授權的皮膚例圖，不是你的照片" : "已選取、尚待確認的膚況照片"} />
        </LocalPhotoGuide><span>{isExample ? "範例照片・確認後再開始分析" : isSample ? "公開例圖・非你的膚況" : "已選照片・只在按下分析後傳送"}</span></div> :
          <div className={styles.empty}><CameraIcon/><strong>拍攝一張正面照片</strong><p>均勻光線，關閉美肌與濾鏡。</p></div>}
        {!cameraOpen && !exampleFraming && image && preview && <div className={styles.orientationControl}>
          <label><input type="checkbox" checked={photoFlipped} disabled={busy || preparing || cameraPending} onChange={event => void changePhotoOrientation(event.target.checked)} />左右翻轉（鏡像）</label>
          <p>手機照片若方向相反，可在這裡調整。分析會使用目前顯示的方向。</p>
        </div>}
        <details className={styles.privacyNotice}><summary>照片與隱私</summary><p>照片只會在你按下分析後送至伺服器，原圖不留存，也不會用於訓練。</p></details>
        {!cameraOpen && !exampleFraming && <div className={styles.actions}><button className={styles.primary} type="button" disabled={busy || preparing || cameraPending} onClick={() => fileInput.current?.click()}>選擇照片</button>
          <button className={styles.secondary} type="button" disabled={busy || preparing || cameraPending} onClick={() => void openCamera()}><CameraIcon/>開啟相機</button></div>}
        {cameraPending && <button className={styles.textButton} type="button" onClick={stopCamera}>取消等候相機權限</button>}
        {cameraMessage && <div className={styles.notice} role="status"><p>{cameraMessage}</p><button className={styles.textButton} type="button" disabled={busy || preparing} onClick={() => nativeCamera.current?.click()}>使用手機相機或選取照片</button></div>}
        {!cameraOpen && !exampleFraming && !image && !isSample &&
          <button className={styles.sample} type="button" disabled={busy || preparing || cameraPending} onClick={() => void loadExample()}>使用範例照片 <span aria-hidden="true">→</span></button>}
        {!cameraOpen && !exampleFraming && <details className={styles.privacyNotice}>
          <summary>其他公開例圖</summary>
          <PublicPhotoExamples onSelect={handlePreparedFile} disabled={busy || preparing || cameraPending} onLoadingChange={setExampleLoading} />
          <button className={styles.sample} type="button" disabled={busy || preparing || !canAnalyze} onClick={() => void analyze(true)}>先用公開例圖，實際測試一次 <span>↗</span></button>
        </details>}
        {isSample && <p className={styles.attribution}>例圖：Dr.Gandikota Raghurama Rao，<a href="https://commons.wikimedia.org/wiki/File:0601_Acne_Vulgaris.jpg" target="_blank" rel="noreferrer">CC BY 4.0</a>。此處只作測試。</p>}
        {preparing && <p role="status">正在處理照片…</p>}
        {image && !cameraOpen && !exampleFraming && <div className={styles.analyzeForm}>
          {faceCheckBlocked && <p role="status">{faceCheck?.sourceKey === photoCheckKey && faceCheck.status === "multiple"
            ? "偵測到多張臉，請更換為單人照片後再分析。"
            : faceCheck?.sourceKey === photoCheckKey && faceCheck.status === "unavailable"
              ? "無法完成照片人臉數檢查，暫不送出分析。請重新選擇照片，或改用支援此功能的瀏覽器。"
              : "正在檢查照片是否有多人，完成後才能開始分析。"}</p>}
          {faceCheck?.sourceKey === photoCheckKey && faceCheck.qualityNeedsReview && <div>
            <p>照片可能偏暗、過亮或缺少清楚細節，建議調整光線、對焦後重新拍攝。</p>
            <label><input type="checkbox" disabled={busy} checked={qualityReviewedFor === photoCheckKey}
              onChange={event => setQualityReviewedFor(event.target.checked ? photoCheckKey : null)} />我已檢查照片，想分析的皮膚細節仍清楚可見</label>
          </div>}
          <label><input type="checkbox" disabled={busy || localizationBlocked} checked={fullFaceConfirmed}
            onChange={event => { setFullFaceFor(event.target.checked ? preview : null); setPartialFaceFor(event.target.checked ? null : photoCheckKey); }} />照片包含完整正面臉部（額頭、雙頰、鼻子及下巴皆清楚可見）</label>
          <p>完整單人輪廓通過檢查時會自動勾選；若有遮擋或只拍局部，請取消。部位仍是候選判斷；缺少依據時顯示待確認。</p>
          <details className={styles.privacyNotice}>
            <summary>補充感受（選填）</summary>
            <label htmlFor="photo-note">補充說明</label>
            <textarea id="photo-note" maxLength={500} disabled={busy} value={note} onChange={event => setNote(event.target.value)} placeholder="例如：洗臉後有緊繃感，已持續三天。" />
          </details>
          <button className={styles.primary} disabled={busy || preparing || !canAnalyze || faceCheckBlocked || qualityReviewBlocked} type="button" onClick={() => void analyze(false)}>{busy ? availability.checking ? "確認分析連線…" : "正在觀察照片…" : "開始分析"}</button>
          <div className={styles.photoOptions}>
            <button className={styles.textButton} disabled={busy || preparing} type="button" onClick={retake}>{isExample ? "返回取景" : "重新拍攝"}</button>
            <button className={styles.textButton} disabled={busy || preparing} type="button" onClick={clearPhoto}>移除照片</button>
          </div></div>}
      </section>
      <section className={styles.card} aria-label="照片分析結果" aria-live="polite" aria-busy={busy}>
        <div className={styles.cardTitle}><h2>02 <span>分析結果</span></h2></div>
        {error ? <div className={styles.error} role="alert"><strong>這次尚未完成</strong><p>{error}</p>{error.includes("登入") && <Link href="/login?next=%2Fskin-photo" target="_blank" rel="noopener noreferrer">另開分頁登入 →</Link>}</div> : busy ?
          <div className={styles.wait}><span className={styles.pulse}/><h3>{availability.checking ? "正在確認分析連線" : "正在觀察這張照片"}</h3><p>{availability.checking ? "連線確認後才會傳送照片。" : "正在整理可見特徵與照片限制，請稍候。"}</p></div> : !report ?
          <div className={styles.explain}><h3>可辨識特徵</h3><div className={styles.tags}>{Object.values(labels).map(label => <span key={label}>{label}</span>)}</div><p>結果會包含可能的部位、可見描述與補充問題。照片無法取代你實際的感受，也不是疾病診斷。</p></div> :
          <PhotoAnalysisResult
            report={report}
            preview={preview}
            isExample={isExample || isSample}
            recordAction={recordAction}
            onRetake={retake}
            onReselect={() => fileInput.current?.click()}
          />}
        <PhotoModelMetrics />
      </section>
    </div>
    {report?.twin && !busy && !error && <MslModules twin={report.twin} preview={preview}>{recordAction}</MslModules>}
  </div>;
}
