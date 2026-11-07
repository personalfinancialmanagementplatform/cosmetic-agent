"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject, type PointerEvent as ReactPointerEvent, type MouseEvent as ReactMouseEvent } from "react";
import { clampCamera, fitCamera, normalizeBounds, panCamera, pointerPair, scaleLimits, screenPaddingToLogical, screenToLogical, zoomCamera, type Bounds, type Camera, type Point } from "./whiteboard-camera.mjs";

type Options = { minScale?: number; maxScale?: number; onPinchStart?: () => void };
type TrackedPointer = Point & { kind: "background" | "node"; pointerType: string };
type FitOptions = { padding?: number; maxScale?: number };
type CameraUpdate = Partial<Camera> | ((current: Camera) => Partial<Camera>);

const sameCamera = (a: Camera, b: Camera) => a.x === b.x && a.y === b.y && a.scale === b.scale && a.width === b.width && a.height === b.height;

/** A transform-only whiteboard camera. Put its bindings on the viewport wrapper. */
export function useWhiteboardCamera(viewportRef: RefObject<HTMLDivElement | null>, options: Options = {}) {
  const [camera, updateCamera] = useState<Camera>({ x: 0, y: 0, scale: 1, width: 1, height: 1 });
  const [isPanning, setPanning] = useState(false);
  const cameraRef = useRef(camera);
  const optionsRef = useRef(options);
  optionsRef.current = options;
  const boundsRef = useRef<Bounds | null>(null);
  const pointers = useRef(new Map<number, TrackedPointer>());
  const pinchActive = useRef(false);
  const dragging = useRef(false);
  const gestureDistance = useRef(0);
  const suppressClickUntil = useRef(0);
  const frameRef = useRef<number | null>(null);
  const mounted = useRef(true);

  const commit = useCallback((next: Camera, immediate = false) => {
    const bounded = clampCamera(next, boundsRef.current, optionsRef.current);
    cameraRef.current = bounded;
    const publish = () => {
      frameRef.current = null;
      if (mounted.current) updateCamera(previous => sameCamera(previous, cameraRef.current) ? previous : { ...cameraRef.current });
    };
    if (immediate) {
      if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
      publish();
    } else if (frameRef.current === null) {
      frameRef.current = requestAnimationFrame(publish);
    }
  }, []);

  const setCamera = useCallback((update: CameraUpdate) => {
    const current = cameraRef.current;
    commit({ ...current, ...(typeof update === "function" ? update(current) : update) }, true);
  }, [commit]);

  const setContentBounds = useCallback((bounds: Bounds | null) => {
    boundsRef.current = normalizeBounds(bounds);
    // Keep the existing API without imposing a content boundary on free pan.
  }, []);

  const fitBounds = useCallback((bounds: Bounds, fitOptions: FitOptions = {}) => {
    const normalized = normalizeBounds(bounds);
    if (!normalized) return;
    // Fitting a focused neighborhood must not discard the wider pan bounds.
    // The caller explicitly supplies all visible content via setContentBounds.
    const element = viewportRef.current;
    const rect = element?.getBoundingClientRect();
    const viewport = element && element.clientWidth > 0 && element.clientHeight > 0
      ? { width: element.clientWidth, height: element.clientHeight } : cameraRef.current;
    const limits = scaleLimits(optionsRef.current.minScale, optionsRef.current.maxScale);
    commit(fitCamera(normalized, viewport, {
      minScale: limits.minScale,
      maxScale: Math.min(limits.maxScale, fitOptions.maxScale ?? 1),
      padding: screenPaddingToLogical(fitOptions.padding ?? 28, rect, viewport),
    }), true);
  }, [commit, viewportRef]);

  const zoomBy = useCallback((factor: number, anchor?: Point) => {
    const current = cameraRef.current;
    const center = anchor ?? { x: current.width / 2, y: current.height / 2 };
    commit(zoomCamera(current, factor, center, center, optionsRef.current));
  }, [commit]);

  const localPoint = useCallback((clientX: number, clientY: number): Point => {
    const element = viewportRef.current;
    const rect = element?.getBoundingClientRect();
    const viewport = element && element.clientWidth > 0 && element.clientHeight > 0
      ? { width: element.clientWidth, height: element.clientHeight } : cameraRef.current;
    return screenToLogical({ x: clientX, y: clientY }, rect, viewport);
  }, [viewportRef]);

  const releasePointer = useCallback((pointerId: number) => {
    const viewport = viewportRef.current;
    try { if (viewport?.hasPointerCapture(pointerId)) viewport.releasePointerCapture(pointerId); }
    catch { /* A cancelled pointer may already have lost its capture. */ }
  }, [viewportRef]);

  const stopGestures = useCallback(() => {
    const ids = [...pointers.current.keys()];
    pointers.current.clear();
    pinchActive.current = false;
    dragging.current = false;
    if (mounted.current) setPanning(false);
    ids.forEach(releasePointer);
  }, [releasePointer]);

  useLayoutEffect(() => {
    mounted.current = true;
    const viewport = viewportRef.current;
    if (!viewport) return;
    const measure = () => {
      const width = viewport.clientWidth, height = viewport.clientHeight;
      if (width <= 0 || height <= 0) return;
      const current = cameraRef.current;
      commit({ ...current, width, height,
        x: current.width <= 1 ? current.x : current.x + (width - current.width) / 2,
        y: current.height <= 1 ? current.y : current.y + (height - current.height) / 2,
      }, true);
    };
    measure();
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    observer?.observe(viewport);
    window.addEventListener("resize", measure);
    window.addEventListener("blur", stopGestures);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", measure);
      window.removeEventListener("blur", stopGestures);
      stopGestures();
      mounted.current = false;
      if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    };
  }, [commit, stopGestures, viewportRef]);

  useEffect(() => {
    const viewport = viewportRef.current;
    if (!viewport) return;
    const wheel = (event: WheelEvent) => {
      if (event.target instanceof Element && event.target.closest("[data-camera-ignore]")) return;
      // Native listener must be non-passive: prevent the page from zooming or
      // scrolling only while a wheel gesture is inside this whiteboard.
      event.preventDefault();
      const current = cameraRef.current;
      const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? current.height : 1;
      const delta = Math.max(-500, Math.min(500, event.deltaY * unit));
      const anchor = localPoint(event.clientX, event.clientY);
      commit(zoomCamera(current, Math.exp(-delta * (event.ctrlKey ? 0.008 : 0.002)), anchor, anchor, optionsRef.current));
    };
    viewport.addEventListener("wheel", wheel, { passive: false });
    return () => viewport.removeEventListener("wheel", wheel);
  }, [commit, localPoint, viewportRef]);

  const onPointerDownCapture = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    const target = event.target instanceof Element ? event.target : null;
    if (target?.closest("[data-camera-ignore]")) return;
    const node = target?.closest("[data-node-id],[data-edge-id]");
    if (!node && target?.closest("button,a,input,textarea,select,summary")) return;
    if (pointers.current.size >= 2) {
      event.preventDefault(); event.stopPropagation(); return;
    }
    pointers.current.set(event.pointerId, { ...localPoint(event.clientX, event.clientY), kind: node ? "node" : "background", pointerType: event.pointerType });
    const touchPointers = [...pointers.current.entries()].filter(([, point]) => point.pointerType === "touch");
    if (touchPointers.length === 2) {
      pinchActive.current = true;
      dragging.current = true;
      gestureDistance.current = 6;
      setPanning(true);
      optionsRef.current.onPinchStart?.();
      for (const [id] of touchPointers) {
        try { event.currentTarget.setPointerCapture(id); } catch { /* Ignore an already released touch. */ }
      }
      event.preventDefault(); event.stopPropagation();
    } else if (!node && pointers.current.size === 1) {
      gestureDistance.current = 0;
      dragging.current = true;
      event.currentTarget.setPointerCapture(event.pointerId);
      event.preventDefault();
    }
    // For a single finger on a circle, merely observe; its spring drag owns it.
  }, [localPoint]);

  const onPointerMoveCapture = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    const previous = pointers.current.get(event.pointerId);
    if (!previous) return;
    const beforePair = pointerPair([...pointers.current.values()].filter(point => point.pointerType === "touch"));
    const point = localPoint(event.clientX, event.clientY);
    pointers.current.set(event.pointerId, { ...previous, ...point });
    const afterPair = pointerPair([...pointers.current.values()].filter(item => item.pointerType === "touch"));
    if (pinchActive.current && beforePair && afterPair) {
      commit(zoomCamera(cameraRef.current, afterPair.distance / beforePair.distance, afterPair, beforePair, optionsRef.current));
      suppressClickUntil.current = performance.now() + 650;
      event.preventDefault(); event.stopPropagation();
    } else if (previous.kind === "background" && dragging.current) {
      const dx = point.x - previous.x, dy = point.y - previous.y;
      gestureDistance.current += Math.hypot(dx, dy);
      if (gestureDistance.current >= 4) setPanning(true);
      commit(panCamera(cameraRef.current, dx, dy));
      event.preventDefault(); event.stopPropagation();
    }
  }, [commit, localPoint]);

  const finishPointer = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    const tracked = pointers.current.get(event.pointerId);
    if (!tracked) return;
    const owned = pinchActive.current || tracked.kind === "background";
    if (owned && gestureDistance.current >= 4) suppressClickUntil.current = performance.now() + 650;
    pointers.current.delete(event.pointerId);
    releasePointer(event.pointerId);
    if (pinchActive.current && pointers.current.size === 1) {
      // Continue panning with the remaining finger without a coordinate jump.
      const [id, point] = [...pointers.current.entries()][0];
      pointers.current.set(id, { ...point, kind: "background" });
    }
    if (pointers.current.size < 2) pinchActive.current = false;
    if (!pointers.current.size) { dragging.current = false; setPanning(false); }
    if (owned) { event.preventDefault(); event.stopPropagation(); }
  }, [releasePointer]);

  const onLostPointerCaptureCapture = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    // A circle intentionally loses capture when a second finger starts a pinch;
    // only handle capture loss belonging to the viewport itself.
    if (event.target === event.currentTarget) finishPointer(event);
  }, [finishPointer]);

  const onClickCapture = useCallback((event: ReactMouseEvent<HTMLDivElement>) => {
    if (event.target instanceof Element && event.target.closest("[data-camera-ignore]")) return;
    if (performance.now() < suppressClickUntil.current) { event.preventDefault(); event.stopPropagation(); }
  }, []);

  const viewportBindings = useMemo(() => ({
    onPointerDownCapture, onPointerMoveCapture,
    onPointerUpCapture: finishPointer, onPointerCancelCapture: finishPointer,
    onLostPointerCaptureCapture, onClickCapture,
  }), [onPointerDownCapture, onPointerMoveCapture, finishPointer, onLostPointerCaptureCapture, onClickCapture]);

  return { camera, cameraRef, fitBounds, fit: fitBounds, setContentBounds, setCamera, zoomBy, viewportBindings, isPanning };
}

export default useWhiteboardCamera;
