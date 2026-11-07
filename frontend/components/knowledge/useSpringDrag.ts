"use client";

import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

export type DragOffset = { x: number; y: number };
export type SpringDragBindings = {
  onPointerDown: (event: ReactPointerEvent<HTMLElement>) => void;
  onPointerMove: (event: ReactPointerEvent<HTMLElement>) => void;
  onPointerUp: (event: ReactPointerEvent<HTMLElement>) => void;
  onPointerCancel: (event: ReactPointerEvent<HTMLElement>) => void;
  onLostPointerCapture: (event: ReactPointerEvent<HTMLElement>) => void;
};

type ActiveDrag = {
  id: string;
  pointerId: number;
  element: HTMLElement;
  startX: number;
  startY: number;
  origin: DragOffset;
  lastX: number;
  lastY: number;
  lastTime: number;
  vx: number;
  vy: number;
  moved: boolean;
  scale: number;
};
type Spring = { vx: number; vy: number };

const DRAG_THRESHOLD = 5;
const STIFFNESS = 190;
const DAMPING = 21;
const clampVelocity = (value: number) => Math.max(-1400, Math.min(1400, value));

/**
 * Temporarily displace only the circle being dragged, then spring to its saved
 * graph coordinate. The caller adds these offsets to both node and edge points.
 * Set `touch-action: none` on draggable circles; background scrolling stays free.
 */
export function useSpringDrag(scale = 1) {
  const [offsets, setOffsets] = useState<Record<string, DragOffset>>({});
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const points = useRef<Record<string, DragOffset>>({});
  const active = useRef<ActiveDrag | null>(null);
  const springs = useRef(new Map<string, Spring>());
  const blockedClicks = useRef(new Map<string, number>());
  const frame = useRef<number | null>(null);
  const lastFrame = useRef<number | null>(null);
  const reducedMotion = useRef(false);
  const mounted = useRef(true);
  const scaleRef = useRef(1);
  scaleRef.current = Number.isFinite(scale) ? Math.max(0.01, scale) : 1;
  const tickRef = useRef<(time: number) => void>(() => {});

  const publish = useCallback(() => {
    if (mounted.current) setOffsets({ ...points.current });
  }, []);

  const requestFrame = useCallback(() => {
    if (frame.current === null && mounted.current) {
      frame.current = requestAnimationFrame(time => tickRef.current(time));
    }
  }, []);

  tickRef.current = (time: number) => {
    frame.current = null;
    // Cap the elapsed time after a background-tab pause; no jump or explosion.
    const dt = Math.min(1 / 30, Math.max(1 / 240, (time - (lastFrame.current ?? time - 16.67)) / 1000));
    lastFrame.current = time;
    springs.current.forEach((spring, id) => {
      const point = points.current[id];
      if (!point || reducedMotion.current) {
        delete points.current[id];
        springs.current.delete(id);
        return;
      }
      // Two small semi-implicit steps keep the return smooth on slower frames.
      let { x, y } = point;
      for (let step = 0; step < 2; step += 1) {
        const h = dt / 2;
        spring.vx += (-STIFFNESS * x - DAMPING * spring.vx) * h;
        spring.vy += (-STIFFNESS * y - DAMPING * spring.vy) * h;
        x += spring.vx * h;
        y += spring.vy * h;
      }
      if (Math.hypot(x, y) < 0.15 && Math.hypot(spring.vx, spring.vy) < 2) {
        delete points.current[id];
        springs.current.delete(id);
      } else {
        points.current[id] = { x, y };
      }
    });
    publish();
    if (springs.current.size) requestFrame();
    else lastFrame.current = null;
  };

  useEffect(() => {
    mounted.current = true;
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
    const updatePreference = () => {
      reducedMotion.current = preference.matches;
      if (preference.matches && springs.current.size) {
        springs.current.forEach((_, id) => { delete points.current[id]; });
        springs.current.clear();
        publish();
      }
    };
    updatePreference();
    preference.addEventListener("change", updatePreference);
    return () => {
      mounted.current = false;
      preference.removeEventListener("change", updatePreference);
      if (frame.current !== null) cancelAnimationFrame(frame.current);
      frame.current = null;
      lastFrame.current = null;
      const drag = active.current;
      active.current = null;
      try {
        if (drag?.element.hasPointerCapture(drag.pointerId)) drag.element.releasePointerCapture(drag.pointerId);
      } catch { /* The circle may already have unmounted. */ }
      springs.current.clear();
      blockedClicks.current.clear();
      points.current = {};
    };
  }, [publish]);

  const endDrag = useCallback((cancelled = false) => {
    const drag = active.current;
    if (!drag) return;
    active.current = null;
    setDraggingId(null);
    if (drag.moved || cancelled) blockedClicks.current.set(drag.id, performance.now() + 650);
    // A pause before release should not launch a stale, fast pointer velocity.
    const recent = performance.now() - drag.lastTime < 90;
    if (reducedMotion.current) {
      delete points.current[drag.id];
      publish();
    } else {
      springs.current.set(drag.id, { vx: recent && !cancelled ? drag.vx : 0, vy: recent && !cancelled ? drag.vy : 0 });
      requestFrame();
    }
    try {
      if (drag.element.hasPointerCapture(drag.pointerId)) drag.element.releasePointerCapture(drag.pointerId);
    } catch { /* A cancelled pointer can lose its capture before this callback. */ }
  }, [publish, requestFrame]);

  const finish = useCallback((event: ReactPointerEvent<HTMLElement>, cancelled = false) => {
    if (active.current?.pointerId === event.pointerId) endDrag(cancelled);
  }, [endDrag]);

  // The whiteboard calls this before taking both touch pointers for a pinch.
  const cancelDrag = useCallback(() => endDrag(true), [endDrag]);

  const bind = useCallback((id: string): SpringDragBindings => ({
    onPointerDown(event) {
      if (active.current || event.button !== 0 || event.isPrimary === false) return;
      springs.current.delete(id);
      blockedClicks.current.delete(id);
      const origin = points.current[id] ?? { x: 0, y: 0 };
      const now = performance.now();
      const element = event.currentTarget;
      const renderedScale = element.offsetWidth > 0 ? element.getBoundingClientRect().width / element.offsetWidth : 0;
      // Includes the whiteboard transform and any ancestor CSS zoom/scale.
      const pointerScale = Number.isFinite(renderedScale) && renderedScale > 0 ? renderedScale : scaleRef.current;
      active.current = {
        id, pointerId: event.pointerId, element: event.currentTarget,
        startX: event.clientX, startY: event.clientY, origin,
        lastX: event.clientX, lastY: event.clientY, lastTime: now,
        vx: 0, vy: 0, moved: false, scale: pointerScale,
      };
      event.currentTarget.setPointerCapture(event.pointerId);
      // Keep native focus and click semantics for an ordinary tap.
      event.stopPropagation();
    },
    onPointerMove(event) {
      const drag = active.current;
      if (!drag || drag.id !== id || drag.pointerId !== event.pointerId) return;
      const dx = event.clientX - drag.startX;
      const dy = event.clientY - drag.startY;
      const now = performance.now();
      const elapsed = Math.max(1, now - drag.lastTime) / 1000;
      if (!drag.moved && Math.hypot(dx, dy) >= DRAG_THRESHOLD) {
        drag.moved = true;
        setDraggingId(id);
      }
      if (drag.moved) {
        points.current[id] = { x: drag.origin.x + dx / drag.scale, y: drag.origin.y + dy / drag.scale };
        drag.vx = clampVelocity((event.clientX - drag.lastX) / elapsed / drag.scale);
        drag.vy = clampVelocity((event.clientY - drag.lastY) / elapsed / drag.scale);
        requestFrame();
        event.preventDefault();
      }
      drag.lastX = event.clientX;
      drag.lastY = event.clientY;
      drag.lastTime = now;
      event.stopPropagation();
    },
    onPointerUp(event) { finish(event); },
    onPointerCancel(event) { finish(event, true); },
    onLostPointerCapture(event) { finish(event, true); },
  }), [finish, requestFrame]);

  const consumeClick = useCallback((id: string) => {
    const deadline = blockedClicks.current.get(id);
    blockedClicks.current.delete(id);
    return deadline !== undefined && performance.now() <= deadline;
  }, []);

  return { offsets, bind, consumeClick, draggingId, cancelDrag };
}

export default useSpringDrag;
