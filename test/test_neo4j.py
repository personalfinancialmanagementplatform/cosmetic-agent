from neo4j import GraphDatabase

# 💡 核心修正：把原本打錯的 "25347df8" 改成畫面上真正的網址 "d0b78ab0"
URI = "neo4j+s://d0b78ab0.databases.neo4j.io"
AUTH = ("neo4j", "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA")

print("⏳ 正在嘗試建立真正的 Neo4j 雲端連線...")
with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print("✅ Neo4j 雲端圖資料庫連線成功！")