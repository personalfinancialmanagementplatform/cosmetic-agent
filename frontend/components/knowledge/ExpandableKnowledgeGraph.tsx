"use client";

import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { API_ORIGIN } from "@/lib/api-origin";
import { curatedTopic } from "./curated-topic";
import type { CuratedEdge } from "./curated-model.mjs";
import { createRegistry, buildScene, nextPath, type Registry } from "./focus-scene.mjs";
import { createEdgeGeometry } from "./edge-geometry.mjs";
import { useSpringDrag } from "./useSpringDrag";
import { useWhiteboardCamera } from "./useWhiteboardCamera";
import original from "@/app/knowledge-map/KnowledgeMap.module.css";
import styles from "./ExpandableKnowledgeGraph.module.css";

type InputGraph = { center: { id: string; name: string }; resolution?: { query?: string } };
type Camera = { x: number; y: number; scale: number; width: number; height: number };
type Bounds = { minX: number; minY: number; maxX: number; maxY: number };
type Explanation = { explanation: string; fallback: boolean; provider?: string };

export default function ExpandableKnowledgeGraph({ graph: input }: { graph: InputGraph }) {
  const graph = useMemo(() => curatedTopic.query(input.center.name)!, [input.center.id, input.center.name]);
  const viewportRef = useRef<HTMLDivElement>(null);
  const popupRef = useRef<HTMLElement>(null);
  const registryRef = useRef<Registry | null>(null);
  const cameras = useRef(new Map<string, Camera>());
  const explanationCache = useRef(new Map<string, Explanation>());
  const [ready, setReady] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [path, setPath] = useState<string[]>([]);
  const [otherBranches, setOtherBranches] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<CuratedEdge | null>(null);
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [explaining, setExplaining] = useState(false);
  const dragApiRef = useRef<{ cancelDrag: () => void } | null>(null);
  const { camera, fitBounds, setContentBounds, setCamera, zoomBy, viewportBindings, isPanning } = useWhiteboardCamera(viewportRef, {
    minScale: .4, maxScale: 1.8, onPinchStart: () => dragApiRef.current?.cancelDrag(),
  });
  const [popupHeight, setPopupHeight] = useState(215);
  const drag = useSpringDrag(camera.scale);
  dragApiRef.current = drag;
  const { offsets, bind, consumeClick, draggingId } = drag;
  const markerId = "knowledge-expand-arrow-" + useId().replace(/:/g, "");
  const sceneKey = path.join("/") + (otherBranches ? "/other" : "/overview");

  useLayoutEffect(() => {
    const element = viewportRef.current;
    if (!element) return;
    registryRef.current = createRegistry(graph, { width: element.clientWidth, height: element.clientHeight });
    setReady(true);

  }, [graph]);

  useEffect(() => {
    const media = window.matchMedia("(max-width: 790px)");
    const update = () => setMobile(media.matches);
    update(); media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  const scene = useMemo(() => ready && registryRef.current
    ? buildScene(registryRef.current, graph, path, curatedTopic.relations, otherBranches)
    : null, [ready, graph, path, otherBranches]);

  // Fit uses the resting diagram only. Temporary spring offsets and the
  // explanation bubble never change the camera or shrink the whole graph.
  const layout = useMemo(() => {
    if (!scene) return null;
    const occupied: { left: number; top: number; right: number; bottom: number }[] = [];
    const routes = scene.edges.map((edge, index) => {
      const source = scene.nodes.find(node => node.id === edge.source)!;
      const target = scene.nodes.find(node => node.id === edge.target)!;
      const geometry = createEdgeGeometry({ source, target, nodes: scene.nodes, label: edge.label, index,
        nodeRadius: mobile ? 35 : 40, centerRadius: 34, fontSize: mobile ? 10 : 11, avoidLabels: occupied });
      occupied.push(geometry.labelRect);
      return { edge, source, target, geometry };
    });
    function bounds(activeOnly: boolean): Bounds {
      const nodes = scene!.nodes.filter(node => !activeOnly || !node.isContext);
      const edges = routes.filter(item => !activeOnly || !item.edge.isContext);
      const radius = (node: { isCenter: boolean }) => node.isCenter ? 34 : mobile ? 35 : 40;
      return {
        minX: Math.min(...nodes.map(n => n.x - radius(n)), ...edges.map(e => e.geometry.bounds.minX)),
        minY: Math.min(...nodes.map(n => n.y - radius(n)), ...edges.map(e => e.geometry.bounds.minY)),
        maxX: Math.max(...nodes.map(n => n.x + radius(n)), ...edges.map(e => e.geometry.bounds.maxX)),
        maxY: Math.max(...nodes.map(n => n.y + radius(n)), ...edges.map(e => e.geometry.bounds.maxY)),
      };
    }
    return { routes, allBounds: bounds(false), focusBounds: bounds(true) };
  }, [scene, mobile]);

  const displayedNodes = useMemo(() => scene?.nodes.map(node => ({ ...node,
    x: node.x + (offsets[node.id]?.x ?? 0), y: node.y + (offsets[node.id]?.y ?? 0),
  })) ?? [], [scene, offsets]);

  const geometries = useMemo(() => {
    if (!scene) return [];
    const occupied: { left: number; top: number; right: number; bottom: number }[] = [];
    return scene.edges.map((edge, index) => {
      const source = displayedNodes.find(node => node.id === edge.source)!;
      const target = displayedNodes.find(node => node.id === edge.target)!;
      const geometry = createEdgeGeometry({ source, target, nodes: displayedNodes, label: edge.label, index,
        nodeRadius: mobile ? 35 : 40, centerRadius: 34, fontSize: mobile ? 10 : 11, avoidLabels: occupied });
      occupied.push(geometry.labelRect);
      return { edge, source, target, geometry };
    });
  }, [scene, displayedNodes, mobile]);

  useLayoutEffect(() => {
    if (!layout || camera.width < 1 || camera.height < 1) return;
    const saved = cameras.current.get(sceneKey);
    if (saved && Math.abs(saved.width - camera.width) < 1 && Math.abs(saved.height - camera.height) < 1) {
      setContentBounds(layout.allBounds);
      setCamera(saved);
    } else {
      setContentBounds(layout.allBounds);
      fitBounds(path.length ? layout.focusBounds : layout.allBounds, { padding: 28, maxScale: 1 });
    }
  }, [sceneKey, layout, camera.width, camera.height, path.length, fitBounds, setContentBounds, setCamera]);

  function fitAll() {
    if (!layout) return;
    setContentBounds(layout.allBounds);
    fitBounds(layout.allBounds, { padding: 28, maxScale: 1 });
  }
  function navigate(next: string[], extra = false) {
    cameras.current.set(sceneKey, { ...camera });
    setPath(next); setOtherBranches(extra); setSelectedEdge(null); setSelectedId(null);
  }
  function selectNode(id: string) {
    if (consumeClick(id)) return;
    setSelectedId(id); setSelectedEdge(null);
  }
  function closeDetails() { setSelectedId(null); setSelectedEdge(null); }

  const selectedNode = selectedId ? curatedTopic.node(selectedId) : null;
  const activeRelation = useMemo(() => {
    if (selectedEdge) return selectedEdge;
    if (!selectedId) return null;
    const relations = curatedTopic.relations(selectedId);
    const focus = scene?.focusedId ?? graph.center.id;
    return relations.find(edge => selectedId !== focus && (edge.source === focus || edge.target === focus))
      ?? relations.find(edge => selectedId !== graph.center.id && (edge.source === graph.center.id || edge.target === graph.center.id))
      ?? (selectedId !== graph.center.id ? relations.find(edge => scene?.nodes.some(n => n.id !== selectedId && (n.id === edge.source || n.id === edge.target))) : null)
      ?? null;
  }, [selectedId, selectedEdge, scene, graph.center.id]);
  const explanationNodeId = selectedId ?? selectedEdge?.source ?? null;
  const contextId = activeRelation && explanationNodeId ? (activeRelation.source === explanationNodeId ? activeRelation.target : activeRelation.source) : null;
  const contextNode = contextId ? curatedTopic.node(contextId) : null;
  const detailTitle = selectedNode?.name ?? (selectedEdge ? `${curatedTopic.node(selectedEdge.source)?.name}與${curatedTopic.node(selectedEdge.target)?.name}` : null);
  const sources = [...new Map([...curatedTopic.sources(explanationNodeId ?? ""), ...curatedTopic.sources(contextId ?? ""), ...curatedTopic.sources("", activeRelation?.id)].map(source => [source.id, source])).values()];
  const canonicalSummary = selectedNode?.description ?? (selectedEdge ? curatedTopic.node(selectedEdge.source)?.description : "");
  const explanationKey = `${explanationNodeId ?? ""}:${contextId ?? ""}:${activeRelation?.id ?? ""}`;

  useEffect(() => {
    setExplanation(null); setExplaining(false);
    if (!explanationNodeId || !contextId || !activeRelation) return;
    const cached = explanationCache.current.get(explanationKey);
    if (cached) { setExplanation(cached); return; }
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 10500);
    let active = true;
    setExplaining(true);
    void fetch(`${API_ORIGIN}/api/knowledge/relationship-explanation`, {
      method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ node_id: explanationNodeId, context_node_id: contextId, edge_id: activeRelation.id }), signal: controller.signal,
    }).then(async response => {
      if (!response.ok) throw new Error("explanation_unavailable");
      const data = await response.json() as Explanation;
      if (typeof data.explanation !== "string" || !data.explanation.trim()) throw new Error("empty_explanation");
      if (active) {
        setExplanation(data);
        if (!data.fallback) explanationCache.current.set(explanationKey, data);
      }
    }).catch(() => { if (active) setExplanation({ explanation: canonicalSummary ?? "目前沒有更多關係說明，可查看下方資料來源。", fallback: true }); })
      .finally(() => { window.clearTimeout(timeout); if (active) setExplaining(false); });
    return () => { active = false; controller.abort(); window.clearTimeout(timeout); };
  }, [explanationKey, explanationNodeId, contextId, activeRelation, canonicalSummary]);

  useLayoutEffect(() => {
    const popup = popupRef.current;
    if (!popup) return;
    const observer = new ResizeObserver(() => setPopupHeight(popup.getBoundingClientRect().height));
    observer.observe(popup);
    return () => observer.disconnect();
  }, [detailTitle]);

  const anchor = selectedId ? displayedNodes.find(node => node.id === selectedId) : selectedEdge
    ? (() => { const line = geometries.find(item => item.edge.id === selectedEdge.id); return line ? { x: line.geometry.labelX, y: line.geometry.labelY } : null; })() : null;
  const popupWidth = Math.min(268, Math.max(200, camera.width - 20));
  const anchorX = anchor ? anchor.x * camera.scale + camera.x : camera.width / 2;
  const anchorY = anchor ? anchor.y * camera.scale + camera.y : camera.height / 2;
  const nodeRadius = selectedId ? (selectedId === graph.center.id ? 34 : mobile ? 35 : 40) * camera.scale : 8;
  const gap = nodeRadius + 12;
  const roomRight = camera.width - anchorX - gap - 8;
  const roomLeft = anchorX - gap - 8;
  const roomAbove = anchorY - gap - 8;
  const roomBelow = camera.height - anchorY - gap - 8;
  const popupSide = roomRight >= popupWidth ? "right" : roomLeft >= popupWidth ? "left" : roomBelow >= roomAbove ? "bottom" : "top";
  const popupLimit = popupSide === "top" || popupSide === "bottom"
    ? Math.max(100, popupSide === "top" ? roomAbove : roomBelow) : Math.max(100, camera.height - 16);
  const effectiveHeight = Math.min(popupHeight, popupLimit);
  const desiredLeft = popupSide === "right" ? anchorX + gap : popupSide === "left" ? anchorX - gap - popupWidth : anchorX - popupWidth / 2;
  const left = Math.max(8, Math.min(camera.width - popupWidth - 8, desiredLeft));
  const desiredTop = popupSide === "bottom" ? anchorY + gap : popupSide === "top" ? anchorY - gap - effectiveHeight : anchorY - 30;
  const top = Math.max(8, Math.min(Math.max(8, camera.height - effectiveHeight - 8), desiredTop));
  const hasMore = Boolean(selectedId && scene && curatedTopic.relations(selectedId).some(edge => !scene.nodes.some(node => node.id === (edge.source === selectedId ? edge.target : edge.source))));
  const highlighted = new Set([selectedId, activeRelation?.source, activeRelation?.target].filter(Boolean));

  return <>
    <div className={`${original.graphMeta} ${styles.toolbar}`}>
      <nav className={styles.breadcrumb} aria-label="圖譜探索路徑">
        <button type="button" onClick={() => navigate([])} aria-current={!path.length ? "page" : undefined}>{graph.center.name}</button>
        {path.slice(1).map((id, index) => <span key={id}><span aria-hidden="true"> › </span><button type="button" onClick={() => navigate(path.slice(0, index + 2))} aria-current={id === scene?.focusedId ? "page" : undefined}>{curatedTopic.node(id)?.name}</button></span>)}
      </nav>
      <div className={styles.actions}>
        {path.length ? <button type="button" onClick={() => navigate(path.length > 2 ? path.slice(0, -1) : [])}>← 返回上一層</button> : null}
        {path.length || otherBranches ? <button type="button" onClick={() => navigate([])}>主題總覽</button> : null}
        {!path.length && scene && scene.extraCount > 0 ? <button type="button" aria-pressed={otherBranches} onClick={() => navigate([], !otherBranches)}>{otherBranches ? "主要關聯" : `其他關聯（${scene.extraCount}）`}</button> : null}
        <span className={styles.hint}>輕點看解釋 · 雙指縮放</span>
      </div>
    </div>
    <div ref={viewportRef} className={`${original.graphCanvas} ${styles.viewport}`} aria-label="可縮放及平移的知識圖譜白板" tabIndex={0}
      {...viewportBindings} data-scale={camera.scale} data-camera-x={camera.x} data-camera-y={camera.y} data-panning={isPanning}
      onKeyDown={event => {
        if (event.target !== event.currentTarget) return;
        if (["+", "=", "-", "0"].includes(event.key)) {
          event.preventDefault();
          if (event.key === "0") fitAll(); else zoomBy(event.key === "-" ? 1 / 1.2 : 1.2);
        }
      }}>
      {scene && layout ? <div className={styles.world} data-scene={sceneKey}>
        <div className={styles.plane} style={{ transform: `translate(${camera.x}px, ${camera.y}px) scale(${camera.scale})` }}>
          <svg className={original.edgeLayer} width={Math.max(1, layout.allBounds.maxX + 40)} height={Math.max(1, layout.allBounds.maxY + 40)} aria-label="節點間的關係">
            <defs><marker id={markerId} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto" markerUnits="userSpaceOnUse"><path d="M 1 1 L 7 4 L 1 7" /></marker></defs>
            {geometries.map(({ edge, source, target, geometry }) => <g key={edge.id} role="button" tabIndex={0}
              className={`${original.edgeGroup} ${edge.isContext ? styles.contextEdge : ""}`}
              data-dimmed={Boolean(explanationNodeId && activeRelation?.id !== edge.id)}
              aria-label={`${source.name}，${edge.label}，${target.name}，查看關係解讀`}
              data-edge-id={edge.id} onClick={() => { setSelectedEdge(edge); setSelectedId(null); }}
              onKeyDown={event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setSelectedEdge(edge); setSelectedId(null); } }}>
              <path d={geometry.d} className={styles.edgeHitArea} />
              <path d={geometry.d} fill="none" className={original.edgeLine} markerEnd={`url(#${markerId})`} />
              <text className={original.edgeText} style={{ fontSize: mobile ? 10 : 11 }} x={geometry.labelX} y={geometry.labelY}>{edge.label}</text>
            </g>)}
          </svg>
          {displayedNodes.map(node => <button key={node.id} type="button" {...bind(node.id)}
            className={`${original.node} ${node.isCenter ? original.centerNode : ""} ${node.id === scene.focusedId && path.length ? styles.focusNode : ""}`}
            style={{ "--node-x": `${node.x}px`, "--node-y": `${node.y}px`, ...(node.isCenter ? { "--node-size": "68px" } : {}) } as CSSProperties}
            data-kind={node.type.toLowerCase()} data-context={node.isContext} data-dragging={draggingId === node.id}
            data-dimmed={Boolean(explanationNodeId && !highlighted.has(node.id))}
            data-node-id={node.id} data-world-x={node.x} data-world-y={node.y}
            aria-label={`${node.name}，查看關係解讀`} aria-pressed={selectedId === node.id} onClick={() => selectNode(node.id)}>
            <strong className={styles.nodeLabel} style={node.isCenter ? { fontSize: 14 } : undefined}>{node.name}</strong>
          </button>)}
        </div>
      </div> : null}
    </div>
    {detailTitle ? <div className={styles.popupLayer}>
      <aside ref={popupRef} className={styles.bubble} data-camera-ignore style={{ left, top, width: popupWidth, maxHeight: popupLimit, "--pointer-y": `${Math.max(22, Math.min(popupHeight - 24, anchorY - top))}px` } as CSSProperties}
        data-side={popupSide} aria-label="節點關係解讀" onKeyDown={event => { if (event.key === "Escape") closeDetails(); }}>
        <button type="button" className={styles.close} aria-label="關閉關係解讀" onClick={closeDetails}>×</button>
        <span className={styles.eyebrow}>{explaining ? "正在解讀關係…" : explanation && !explanation.fallback ? "AI 關係解讀" : "知識摘要"}</span>
        <strong className={styles.bubbleTitle}>{detailTitle}</strong>
        {activeRelation && contextNode ? <span className={styles.relation}>與「{contextNode.name}」· {activeRelation.relation_label}</span> : null}
        <p className={styles.definition} aria-live="polite" aria-busy={explaining}>{explanation?.explanation ?? canonicalSummary}</p>
        {sources.length ? <details className={styles.sources} key={explanationKey}><summary>資料來源（{sources.length}）</summary><ul>{sources.map(source => <li key={source.id}><a href={source.url} target="_blank" rel="noopener noreferrer">{source.publisher} · {source.title}</a></li>)}</ul></details> : null}
        <div className={styles.bubbleFooter}>
          {hasMore && selectedId ? <button type="button" className={styles.expand} onClick={() => selectedId === graph.center.id ? navigate([], !otherBranches) : navigate(nextPath(path, graph.center.id, selectedId))}>展開相關節點 <span aria-hidden="true">↓</span></button> : <span className={styles.endHint}>點其他節點，繼續探索</span>}
        </div>
      </aside>
    </div> : null}
    <div className={styles.zoomControls} role="group" aria-label="圖譜縮放工具" data-camera-ignore>
      <button type="button" aria-label="縮小圖譜" disabled={camera.scale <= .4001} onClick={() => zoomBy(1 / 1.2)}>−</button>
      <output aria-label="目前縮放比例">{Math.round(camera.scale * 100)}%</output>
      <button type="button" aria-label="放大圖譜" disabled={camera.scale >= 1.7999} onClick={() => zoomBy(1.2)}>＋</button>
      <span className={styles.controlDivider} aria-hidden="true" />
      <button type="button" className={styles.fitButton} aria-label="全圖置中" onClick={fitAll}>置中</button>
    </div>
    <div className={`${original.graphFooter} ${styles.footer}`}><p className={styles.hint}>拖動空白處移動畫布 · 拖動節點後回彈</p></div>
  </>;
}
