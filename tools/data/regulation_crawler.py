"""
台灣化妝品法規爬蟲
來源：全國法規資料庫 law.moj.gov.tw
"""
import requests
import re
import time
from bs4 import BeautifulSoup
from FlagEmbedding import BGEM3FlagModel
from pymongo import MongoClient, UpdateOne

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"
headers = {"User-Agent": "Mozilla/5.0"}

# 目標法規
LAWS = [
    {"name": "化妝品衛生安全管理法", "pcode": "L0030013", "type": "law"},
    {"name": "化妝品衛生安全管理法施行細則", "pcode": "L0030013A", "type": "law"},
    {"name": "藥事法", "pcode": "L0030001", "type": "law"},
    {"name": "化妝品標示宣傳廣告涉及醫療效能認定準則", "pcode": "L0030093", "type": "guideline"},
]

# 手動整理的禁用宣稱詞句（食藥署公告，JS 載不到改手動）
BANNED_CLAIMS = [
    {"article": "禁用1", "text": "化妝品不得宣稱：治療、醫治、治癒任何疾病或症狀"},
    {"article": "禁用2", "text": "化妝品不得宣稱：具有醫療效能，如「消炎」「殺菌」「抗菌」"},
    {"article": "禁用3", "text": "化妝品不得宣稱：改變人體生理機能，如「促進新陳代謝」（有療效意味）"},
    {"article": "禁用4", "text": "化妝品不得宣稱：「醫師推薦」「皮膚科醫師認證」等醫師背書"},
    {"article": "禁用5", "text": "化妝品不得宣稱：「消除痘痘」「治療粉刺」，應改為「幫助改善痘痘外觀」"},
    {"article": "禁用6", "text": "化妝品不得宣稱：「除皺」，應改為「撫紋」「淡化細紋外觀」"},
    {"article": "禁用7", "text": "化妝品不得宣稱：「美白」含有療效意涵時，僅可宣稱「提亮膚色」「均勻膚色」"},
    {"article": "禁用8", "text": "化妝品不得宣稱：「減肥」「瘦身」「消脂」等體型改變效果"},
    {"article": "禁用9", "text": "化妝品不得宣稱：「生髮」「止落髮」，應改為「使頭髮顯得豐盈」"},
    {"article": "禁用10", "text": "化妝品不得宣稱：「抗過敏」（有醫療效能意味），可宣稱「適合敏感肌膚使用」"},
    {"article": "禁用11", "text": "化妝品不得宣稱：「促進傷口癒合」「修復受損細胞」等細胞層次療效"},
    {"article": "禁用12", "text": "化妝品不得宣稱：含有處方藥成分或暗示藥品等級"},
]

ALLOWED_CLAIMS = [
    {"article": "允許1", "text": "化妝品得宣稱：清潔、保濕、滋潤、滋養皮膚"},
    {"article": "允許2", "text": "化妝品得宣稱：使皮膚柔軟、光滑、細緻"},
    {"article": "允許3", "text": "化妝品得宣稱：提亮膚色、均勻膚色、明亮感"},
    {"article": "允許4", "text": "化妝品得宣稱：撫紋、淡化細紋外觀（非治療皺紋）"},
    {"article": "允許5", "text": "化妝品得宣稱：幫助改善痘痘外觀（非治療）"},
    {"article": "允許6", "text": "化妝品得宣稱：適合敏感肌膚使用（非抗過敏）"},
    {"article": "允許7", "text": "化妝品得宣稱：防止或減少皺紋產生（外觀層面）"},
    {"article": "允許8", "text": "化妝品得宣稱：使皮膚顯得緊緻有彈性"},
    {"article": "允許9", "text": "化妝品得宣稱：防曬、隔離紫外線（需標示 SPF/PA）"},
    {"article": "允許10", "text": "化妝品得宣稱：遮蓋、修飾膚色不均（彩妝功能）"},
]


def fetch_law(pcode: str, law_name: str) -> list[dict]:
    """用全國法規資料庫 API 抓法條"""
    url = f"https://law.moj.gov.tw/api/CH/Law/Law/{pcode}"
    resp = requests.get(url, headers=headers, timeout=15)
    
    if resp.status_code != 200:
        print(f"  API 回應 {resp.status_code}")
        return []
    
    data = resp.json()
    chunks = []
    
    # 法條在 LawArticles 裡
    articles = data.get('LawArticles', {}).get('LawArticle', [])
    for art in articles:
        article_no = art.get('ArticleNo', '')
        content = art.get('ArticleContent', '')
        if not content:
            continue
        chunks.append({
            'law_name': law_name,
            'article': article_no,
            'text': f"第{article_no}條 {content}"[:600],
            'type': 'article',
        })
    
    return chunks


def build_all_chunks() -> list[dict]:
    all_chunks = []

    # 爬法條
    for law in LAWS:
        print(f"爬取：{law['name']}")
        try:
            chunks = fetch_law(law['url'], law['name'])
            for c in chunks:
                c['law_type'] = law['type']
            all_chunks.extend(chunks)
            print(f"  取得 {len(chunks)} 條")
        except Exception as e:
            print(f"  失敗：{e}")
        time.sleep(1)

    # 手動法規
    print("加入禁用宣稱詞句...")
    for c in BANNED_CLAIMS:
        all_chunks.append({
            'law_name': '化妝品不得宣稱詞句',
            'article': c['article'],
            'text': c['text'],
            'type': 'banned_claim',
            'law_type': 'guideline',
        })

    print("加入允許宣稱詞句...")
    for c in ALLOWED_CLAIMS:
        all_chunks.append({
            'law_name': '化妝品得宣稱詞句',
            'article': c['article'],
            'text': c['text'],
            'type': 'allowed_claim',
            'law_type': 'guideline',
        })

    return all_chunks


if __name__ == '__main__':
    # Step 1：抓資料
    chunks = fetch_law(law['pcode'], law['name'])
    print(f"\n總共 {len(chunks)} 個 chunk")

    # Step 2：embedding
    print("\n載入 BGE-M3...")
    model = BGEM3FlagModel('BAAI/bge-m3', use_fp16=True)

    texts = [c['text'] for c in chunks]
    print(f"開始 embedding {len(texts)} 筆...")
    embeddings = model.encode(texts, batch_size=32)['dense_vecs']
    print("embedding 完成")

    # Step 3：存入 MongoDB
    client = MongoClient(MONGO_URI)
    col = client['cosmetic_rag']['regulations']

    ops = []
    for i, chunk in enumerate(chunks):
        doc_id = f"reg_{chunk['law_name']}_{chunk['article']}_{i}"
        doc = {
            '_id': doc_id,
            'law_name': chunk['law_name'],
            'article': chunk['article'],
            'text': chunk['text'],
            'type': chunk.get('type', 'article'),
            'law_type': chunk.get('law_type', 'law'),
            'embedding': embeddings[i].tolist(),
        }
        ops.append(UpdateOne({'_id': doc_id}, {'$set': doc}, upsert=True))

    result = col.bulk_write(ops)
    print(f"\n✅ 存入完成：upserted={result.upserted_count}")
    print(f"regulations collection 總筆數：{col.count_documents({})}")
    client.close()