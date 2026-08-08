import { Icon } from "@/components/Icon";
import { PageHeader } from "@/components/PageHeader";

const offers = [
  { label: "NEW", title: "新手任務禮", text: "完成基本資料與首次膚況紀錄，解鎖專屬折價券。", icon: "gift" as const },
  { label: "PICK", title: "本週個人化精選", text: "依照你的膚質、偏好與近期需求整理推薦清單。", icon: "heart" as const },
  { label: "SHOP", title: "前往三友藥妝", text: "確認商品後，再前往合作通路查看活動與庫存。", icon: "store" as const }
];

export default function TomodsPage() {
  return (
    <div className="content-wrap tomods-page">
      <PageHeader eyebrow="TOMOD'S ZONE" title="三友專區" description="保留合作導流功能，視覺改成復古少女雜誌的優惠專欄。"/>

      <section className="tomods-banner retro-frame">
        <div className="banner-copy"><span>MEMBER SPECIAL</span><h2>完成任務，領取你的專屬美妝小禮 ♡</h2><p>用簽到、膚況紀錄與個人化推薦，讓優惠變成下一步可執行的購物行動。</p><button className="glossy-primary">查看我的優惠</button></div>
        <div className="coupon-ticket"><span>BLINK COUPON</span><strong>NT$50</strong><small>消費滿額即可使用</small><i>♡</i></div>
      </section>

      <section className="offer-grid">
        {offers.map((offer) => (
          <article className="offer-card" key={offer.title}>
            <span className="offer-label">{offer.label}</span>
            <div className="offer-icon"><Icon name={offer.icon}/></div>
            <h2>{offer.title}</h2><p>{offer.text}</p>
            <button>查看內容 <Icon name="arrow"/></button>
          </article>
        ))}
      </section>
    </div>
  );
}
