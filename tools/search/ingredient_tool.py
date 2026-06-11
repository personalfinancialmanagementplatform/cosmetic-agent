# tools/search/ingredient_tool.py
from neo4j import GraphDatabase

class IngredientLookupTool:
    def __init__(self):
        self.uri = "neo4s://d0b78ab0.databases.neo4j.io"
        self.user = "neo4j"
        self.password = "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA"
        self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password), keep_alive=True)

    def close(self):
        self.driver.close()

    def get_node_data(self, keyword: str) -> dict:
        """【任務 A】去 Neo4j 網子裡精準摸出成分球的基本常識身分證"""
        cypher = """
        MATCH (i:Ingredient)
        WHERE i.name_zh CONTAINS $keyword OR $keyword CONTAINS i.name_zh
        RETURN i {.*} AS data LIMIT 1
        """
        with self.driver.session() as session:
            res = session.run(cypher, keyword=keyword).single()
            return res["data"] if res else None

# 實例化，讓外部直接 import 呼叫
ingredient_lookup_tool = IngredientLookupTool()