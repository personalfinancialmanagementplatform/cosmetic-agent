import Link from "next/link";
import { FaceMap } from "@/components/FaceMap";
import { Icon } from "@/components/Icon";
import { PageHeader } from "@/components/PageHeader";

const regionSummary = [
  { name: "T 字部位", score: 72, note: "出油略有上升" },
  { name: "左臉頰", score: 88, note: "整體穩定" },
  { name: "右臉頰", score: 84, note: "偶爾乾燥" },
  { name: "下巴", score: 64, note: "粉刺需觀察" }
];

export default function SkinReportPage() {
  return (
    <div className="content-wrap report-page">
      <PageHeader eyebrow="SKIN DIARY" title="膚況分析報告" description="將 5–14 天的紀錄整理成臉部區域與趨勢摘要。"/>

      <section className="report-hero-grid">
        <div className="retro-frame face-report-card">
          <span className="section-tab">本週臉部地圖</span>
          <FaceMap compact/>
          <div className="report-legend"><span><i className="mint-dot"/>穩定</span><span><i className="purple-dot"/>需觀察</span><span><i className="coffee-dot"/>較明顯</span></div>
        </div>

        <div className="retro-frame summary-panel">
          <span className="section-tab lavender">14 DAY SUMMARY</span>
          {regionSummary.map((item) => (
            <div className="summary-row" key={item.name}>
              <div><strong>{item.name}</strong><small>{item.note}</small></div>
              <div className="progress-track"><i style={{ width: `${item.score}%` }}/></div>
              <b>{item.score}%</b>
            </div>
          ))}
          <div className="report-days"><span>已累積紀錄</span><strong>8 / 14 天</strong></div>
        </div>
      </section>

      <section className="retro-frame conclusion-card">
        <div className="conclusion-badge"><Icon name="sparkle"/></div>
        <div><span>綜合評估</span><h2>整體穩定，但 T 字部位出油與下巴粉刺需要持續觀察。</h2><p>建議維持溫和清潔與基礎保濕，避免同時新增多項刺激性產品，並持續紀錄。</p></div>
        <Link className="glossy-primary" href="/skin-record">新增今日紀錄</Link>
      </section>

      <section className="history-strip">
        {["7/22", "7/23", "7/24", "7/25", "今天"].map((date, index) => <article key={date} className={index === 4 ? "active" : ""}><span>{date}</span><b>{index === 1 ? "乾燥" : index === 3 ? "出油" : "穩定"}</b><small>程度 {index === 3 ? 3 : 2}</small></article>)}
      </section>
    </div>
  );
}
