"""
台灣化妝品法規 RAG 知識庫建立腳本
來源：化粧品衛生安全管理法暨相關法規彙編（113年12月）
"""
import requests
import re
import fitz
from FlagEmbedding import BGEM3FlagModel
from pymongo import MongoClient, UpdateOne

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"
headers = {"User-Agent": "Mozilla/5.0"}

PDF_SOURCES = [
    {
        "name": "化粧品衛生安全管理法暨相關法規彙編",
        "url": "https://www.tw-cosmetic.com/upload/files/%E5%8F%B0%E7%81%A3_%E5%8C%96%E7%B2%A7%E5%93%81%E8%A1%9B%E7%94%9F%E5%AE%89%E5%85%A8%E7%AE%A1%E7%90%86%E6%B3%95%E6%9A%A8%E7%9B%B8%E9%97%9C%E6%B3%95%E8%A6%8F%E5%BD%99%E7%B7%A8_202412.pdf",
        "type": "law"
    },
    {
        "name": "化粧品衛生安全管理法常見問題彙編",
        "url": "https://www.fda.gov.tw/tc/includes/GetFile.ashx?id=f637111364087109557&type=3&iid=10989",
        "type": "faq"
    },
    {
        "name": "化粧品優良製造準則",
        "url": "https://www.fda.gov.tw/tc/includes/GetFile.ashx?id=f637013027027407246",
        "type": "guideline"
    },
]

# 手動整理禁用/允許宣稱詞句
MANUAL_CHUNKS = [
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用1", "type": "banned_claim",
     "text": "化妝品不得宣稱治療、醫治、治癒任何疾病或症狀，不得有醫療效能宣稱"},
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用2", "type": "banned_claim",
     "text": "化妝品不得宣稱消炎、殺菌、抗菌等具醫療效能意味的詞句"},
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用3", "type": "banned_claim",
     "text": "化妝品不得宣稱醫師推薦、皮膚科醫師認證、醫美等級等醫師背書詞句"},
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用4", "type": "banned_claim",
     "text": "化妝品不得宣稱消除痘痘、治療粉刺，應改為幫助改善痘痘外觀"},
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用5", "type": "banned_claim",
     "text": "化妝品不得宣稱除皺，應改為撫紋、淡化細紋外觀"},
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用6", "type": "banned_claim",
     "text": "化妝品不得宣稱減肥、瘦身、消脂等體型改變效果"},
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用7", "type": "banned_claim",
     "text": "化妝品不得宣稱抗過敏（有醫療效能意味），可宣稱適合敏感肌膚使用"},
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用8", "type": "banned_claim",
     "text": "化妝品不得宣稱促進傷口癒合、修復受損細胞等細胞層次療效"},
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用9", "type": "banned_claim",
     "text": "化妝品不得宣稱生髮、止落髮，應改為使頭髮顯得豐盈"},
    {"law_name": "化妝品不得宣稱詞句", "article": "禁用10", "type": "banned_claim",
     "text": "化妝品不得宣稱美白含有療效意涵，僅可宣稱提亮膚色、均勻膚色"},
    {"law_name": "化妝品得宣稱詞句", "article": "允許1", "type": "allowed_claim",
     "text": "化妝品得宣稱清潔、保濕、滋潤、滋養皮膚"},
    {"law_name": "化妝品得宣稱詞句", "article": "允許2", "type": "allowed_claim",
     "text": "化妝品得宣稱使皮膚柔軟、光滑、細緻"},
    {"law_name": "化妝品得宣稱詞句", "article": "允許3", "type": "allowed_claim",
     "text": "化妝品得宣稱提亮膚色、均勻膚色、明亮感"},
    {"law_name": "化妝品得宣稱詞句", "article": "允許4", "type": "allowed_claim",
     "text": "化妝品得宣稱撫紋、淡化細紋外觀（非治療皺紋）"},
    {"law_name": "化妝品得宣稱詞句", "article": "允許5", "type": "allowed_claim",
     "text": "化妝品得宣稱幫助改善痘痘外觀（非治療）"},
    {"law_name": "化妝品得宣稱詞句", "article": "允許6", "type": "allowed_claim",
     "text": "化妝品得宣稱適合敏感肌膚使用（非抗過敏）"},
    {"law_name": "化妝品得宣稱詞句", "article": "允許7", "type": "allowed_claim",
     "text": "化妝品得宣稱使皮膚顯得緊緻有彈性"},
    {"law_name": "化妝品得宣稱詞句", "article": "允許8", "type": "allowed_claim",
     "text": "化妝品得宣稱防曬、隔離紫外線（需標示SPF/PA值）"},
]


def download_and_parse_pdf(url: str, law_name: str, doc_type: str) -> list[dict]:
    print(f"  下載 PDF...")
    resp = requests.get(url, headers=headers, timeout=30)
    if resp.status_code != 200:
        print(f"  失敗：{resp.status_code}")
        return []

    # 解析 PDF
    doc = fitz.open(stream=resp.content, filetype="pdf")
    chunks = []
    full_text = ""

    for page in doc:
        full_text += page.get_text() + "\n"

    # 按條文切割（找「第X條」或「QX」）
    if doc_type == "faq":
        # Q&A 格式
        parts = re.split(r'(Q\d+)', full_text)
        for i in range(1, len(parts), 2):
            q_num = parts[i]
            content = parts[i+1].strip() if i+1 < len(parts) else ""
            if len(content) > 30:
                chunks.append({
                    "law_name": law_name,
                    "article": q_num,
                    "text": f"{q_num} {content[:500]}",
                    "type": "faq",
                })
    else:
        # 法條格式
        parts = re.split(r'(第\s*[一二三四五六七八九十百\d]+\s*條)', full_text)
        for i in range(1, len(parts), 2):
            article = parts[i].strip()
            content = parts[i+1].strip() if i+1 < len(parts) else ""
            if len(content) > 20:
                chunks.append({
                    "law_name": law_name,
                    "article": article,
                    "text": f"{article} {content[:500]}",
                    "type": "article",
                })

    print(f"  解析到 {len(chunks)} 個 chunk")
    return chunks


if __name__ == '__main__':
    all_chunks = []

    # Step 1：下載解析 PDF
    for source in PDF_SOURCES:
        print(f"\n處理：{source['name']}")
        chunks = download_and_parse_pdf(
            source['url'], source['name'], source['type']
        )
        all_chunks.extend(chunks)

    # Step 2：加入手動整理的宣稱詞句
    print(f"\n加入手動宣稱詞句：{len(MANUAL_CHUNKS)} 筆")
    all_chunks.extend(MANUAL_CHUNKS)

    print(f"\n總共 {len(all_chunks)} 個 chunk")

    # Step 3：embedding
    print("\n載入 BGE-M3...")
    model = BGEM3FlagModel('BAAI/bge-m3', use_fp16=True)
    texts = [c['text'] for c in all_chunks]
    print(f"開始 embedding {len(texts)} 筆...")
    embeddings = model.encode(texts, batch_size=32)['dense_vecs']
    print("embedding 完成")

    # Step 4：存入 MongoDB
    client = MongoClient(MONGO_URI)
    col = client['cosmetic_rag']['regulations']

    ops = []
    for i, chunk in enumerate(all_chunks):
        doc_id = f"reg_{chunk['law_name']}_{chunk['article']}_{i}"
        doc = {
            '_id': doc_id,
            'law_name': chunk['law_name'],
            'article': chunk.get('article', ''),
            'text': chunk['text'],
            'type': chunk.get('type', 'article'),
            'embedding': embeddings[i].tolist(),
        }
        ops.append(UpdateOne({'_id': doc_id}, {'$set': doc}, upsert=True))

    result = col.bulk_write(ops)
    print(f"\n✅ 存入完成：upserted={result.upserted_count}")
    print(f"regulations 總筆數：{col.count_documents({})}")
    client.close()