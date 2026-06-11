import os
from database.db_connect import db_instance

def sync_db_to_local_input():
    # 1. 確保地端 input 資料夾存在
    input_dir = "input"
    if not os.path.exists(input_dir):
        os.makedirs(input_dir)
        print(f"📁 已在地端建立資料夾: {input_dir}")

    # 2. 從資料庫抓取成分 (ingredients)
    db = db_instance.client['cosmetic_rag']
    ingredients = db.ingredients.find()
    
    count = 0

    for ing in ingredients:
        filename = f"{input_dir}/{ing['_id']}.md"
        
        # 💡 建立更具敘述性的 Markdown 內容
        content = f"# {ing['ingredient_name_zh']} ({ing['ingredient_name_en']})\n\n"
        content += f"**成分類型**: {ing.get('ingredient_type', '未知')}\n\n"
        
        # 將列表轉換為敘述，增加 LLM 提取關係的成功率
        benefits = "、".join(ing.get('benefits', []))
        content += f"**主要功效**: 這種成分具有 {benefits} 等功效。\n\n"
        
        suitable = "、".join(ing.get('suitable_for', []))
        content += f"**適用對象**: 適合用於 {suitable} 等膚況。\n\n"
        
        avoid = "、".join(ing.get('avoid_for', []))
        content += f"**不建議對象**: 應避免用於 {avoid} 等情況。\n\n"
        
        risks = "、".join(ing.get('risks', []))
        content += f"**潛在風險**: 使用時可能產生 {risks} 等副作用。\n\n"
        
        usage = "；".join(ing.get('usage_notes', []))
        content += f"**使用注意事項**: {usage}\n"
    
        with open(filename, "w", encoding="utf-8") as f:
            f.write(content)
   
        count += 1
    
    print(f"✅ 同步完成！共在地端產出 {count} 筆成分檔案。")

if __name__ == "__main__":
    sync_db_to_local_input()