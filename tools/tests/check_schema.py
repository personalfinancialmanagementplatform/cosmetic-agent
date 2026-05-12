from pymongo import MongoClient

uri = "REMOVED_EXPOSED_CREDENTIAL"
client = MongoClient(uri)
db = client['cosmetic_rag']

print("=== skin_concerns 所有 ID ===")
for doc in db['skin_concerns'].find({}, {'_id': 1, 'name_zh': 1, 'normalized_name': 1}):
    print(f"  {doc['_id']} | {doc.get('name_zh','')} | {doc.get('normalized_name','')}")

print("\n=== risk_rules conditions 值 ===")
conditions_values = set()
for doc in db['risk_rules'].find({}, {'conditions': 1}):
    for c in doc.get('conditions', []):
        conditions_values.add(c.get('value', ''))
print(conditions_values)

client.close()