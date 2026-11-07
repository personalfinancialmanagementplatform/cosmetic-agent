"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import topicData from "../../data/comedone-topic.json";
import { createOverviewLayout, relatedEdges, type TopicGraph } from "./topic-model.mjs";
import styles from "./ComedoneTopicGraph.module.css";

const graph: TopicGraph = topicData;
const nodeById = new Map(graph.nodes.map(node => [node.id, node]));

export function ComedoneTopicGraph({ onExploreOtherTopics }: { onExploreOtherTopics?: () => void }) {
  const stageRef = useRef<HTMLDivElement>(null);
  const nodeRefs = useRef(new Map<string, HTMLButtonElement>());
  const detailHeadingRef = useRef<HTMLHeadingElement>(null);
  const [width, setWidth] = useState(320);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [inspectedId, setInspectedId] = useState<string | null>(null);
  const [detailRootId, setDetailRootId] = useState<string | null>(null);
  const arrowId = useId().replace(/:/g, "");
  const detailId = useId();
  const layout = useMemo(() => createOverviewLayout(width), [width]);
  const branchId = detailRootId ?? selectedId;
  const branch = branchId ? nodeById.get(branchId) : undefined;
  const inspected = inspectedId ? nodeById.get(inspectedId) : undefined;
  const detailEdges = useMemo(() => branchId ? relatedEdges(graph, branchId, branchId === graph.topic_id ? graph.edges.length : 4) : [], [branchId]);
  const shownNode = inspected ?? branch;
  const sourceIds = new Set([
    ...(shownNode?.source_ids ?? []),
    ...detailEdges.filter(edge => !inspectedId || edge.source === inspectedId || edge.target === inspectedId).flatMap(edge => edge.source_ids),
  ]);

  useEffect(() => {
    const element = stageRef.current;
    if (!element) return;
    const update = () => setWidth(Math.max(260, element.clientWidth));
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  function select(id: string) {
    setSelectedId(current => current === id ? null : id);
    setInspectedId(null);
    setDetailRootId(null);
  }

  function closeDetails() {
    const returnId = selectedId;
    setSelectedId(null);
    setInspectedId(null);
    setDetailRootId(null);
    requestAnimationFrame(() => { if (returnId) nodeRefs.current.get(returnId)?.focus(); });
  }

  function exploreDetails(id: string | null) {
    setDetailRootId(id);
    setInspectedId(null);
    requestAnimationFrame(() => detailHeadingRef.current?.focus());
  }

  return (
    <section className={styles.topicPage} aria-label="閉鎖性粉刺知識地圖">
      <header className={styles.header}>
        <div className={styles.navigation}>
          <a href="/">返回首頁</a>
          {onExploreOtherTopics && <button type="button" onClick={onExploreOtherTopics}>搜尋其他主題</button>}
        </div>
        <h1>美妝知識地圖</h1>
        <p>從閉鎖性粉刺，看懂成分與照護的關係</p>
      </header>

      <div className={styles.stage} ref={stageRef}>
        <svg className={styles.connections} viewBox={`0 0 ${layout.width} ${layout.height}`} aria-hidden="true">
          <defs><marker id={arrowId} viewBox="0 0 8 8" refX="6" refY="4" markerWidth="5" markerHeight="5" orient="auto"><path d="M1 1 L6 4 L1 7" /></marker></defs>
          {layout.edges.map(edge => <g key={edge.id} className={selectedId === edge.id ? styles.activeEdge : undefined}>
            <path data-edge="true" d={`M ${edge.source.x} ${edge.source.y} Q ${edge.labelX + (edge.labelX < layout.width / 2 ? -10 : 10)} ${edge.labelY} ${edge.target.x} ${edge.target.y}`} markerEnd={`url(#${arrowId})`} />
          </g>)}
        </svg>
        {layout.edges.map(edge => <span key={edge.id} className={styles.relation} style={{left: edge.labelX, top: edge.labelY}}>{edge.label}</span>)}
        <button type="button" className={styles.center}
          ref={element => { if (element) nodeRefs.current.set(graph.topic_id, element); else nodeRefs.current.delete(graph.topic_id); }}
          style={{left: layout.center.x, top: layout.center.y}}
          aria-label="閉鎖性粉刺，查看完整主題關聯" aria-expanded={selectedId === graph.topic_id}
          aria-controls={detailId} onClick={() => select(graph.topic_id)}>閉鎖性<br />粉刺</button>
        {layout.nodes.map(node => <button
          type="button" key={node.id} className={styles.node}
          ref={element => { if (element) nodeRefs.current.set(node.id, element); else nodeRefs.current.delete(node.id); }}
          style={{left: node.x, top: node.y, width: node.width}}
          aria-expanded={selectedId === node.id} aria-controls={detailId}
          aria-label={`${node.category}：${nodeById.get(node.id)?.label}，${selectedId === node.id ? "收合" : "展開"}關聯`}
          onClick={() => select(node.id)}>
          <small>{node.category}</small><span>{nodeById.get(node.id)?.label}</span>
        </button>)}
      </div>

      <div id={detailId} className={styles.detailArea}>
        {branch ? <section className={styles.details} aria-label={`${branch.label}的關聯`}>
          <div className={styles.detailHeading}><h2 ref={detailHeadingRef} tabIndex={-1}>{branch.label}</h2><button type="button" onClick={closeDetails} aria-label="收合關聯">收合</button></div>
          {detailRootId && <button type="button" className={styles.explore} onClick={() => exploreDetails(null)}>返回主題關聯</button>}
          <p className={styles.description}>{branch.description}</p>
          <ul className={styles.relationships}>
            {detailEdges.map(edge => {
              const otherId = edge.source === branch.id ? edge.target : edge.source;
              const other = nodeById.get(otherId);
              if (!other) return null;
              return <li key={edge.id}><button type="button" aria-pressed={inspectedId === otherId} onClick={() => setInspectedId(current => current === otherId ? null : otherId)}>
                <span>{nodeById.get(edge.source)?.label}<em>{edge.label}</em>{nodeById.get(edge.target)?.label}</span>
                {other.type === "medication" && <small className={styles.drug}>藥品</small>}
                <span className={styles.chevron} aria-hidden="true">›</span>
              </button></li>;
            })}
          </ul>
          {inspected && <div className={styles.nodeDescription}><h3>{inspected.label}</h3><p>{inspected.description}</p>
            <button type="button" className={styles.explore} onClick={() => exploreDetails(inspected.id)}>繼續探索{inspected.label}</button>
          </div>}
          <details className={styles.sources}><summary>查看資料來源</summary><ul>{graph.sources.filter(source => sourceIds.has(source.id)).map(source => <li key={source.id}><a href={source.url} target="_blank" rel="noopener noreferrer">{source.publisher} · {source.title}</a></li>)}</ul></details>
        </section> : <p className={styles.hint}>點選節點展開細節；點中心查看完整主題關聯</p>}
      </div>
      <footer className={styles.footer}>一般知識整理，不作個人診斷或用藥指示。</footer>
    </section>
  );
}
