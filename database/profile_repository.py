from typing import Optional

from neo4j import GraphDatabase


class ProfileRepository:
    def __init__(self):
        # 使用與 KnowledgeSubAgent 相同的 Neo4j 連線方式
        self.neo4j_uri = (
            "neo4j+s://d0b78ab0.databases.neo4j.io"
        )
        self.neo4j_user = "neo4j"
        self.neo4j_password = "REMOVED_EXPOSED_CREDENTIAL"

        self.neo4j_driver = GraphDatabase.driver(
            self.neo4j_uri,
            auth=(
                self.neo4j_user,
                self.neo4j_password,
            ),
            keep_alive=True,
        )

    def verify_connectivity(self) -> None:
        """確認 Neo4j 是否可以正常連線。"""
        self.neo4j_driver.verify_connectivity()

    def create_constraints(self) -> None:
        """建立 User.user_id 唯一約束。"""
        query = """
        CREATE CONSTRAINT user_profile_id_unique IF NOT EXISTS
        FOR (u:User)
        REQUIRE u.user_id IS UNIQUE
        """

        with self.neo4j_driver.session() as session:
            session.run(query).consume()

    def save_profile(
        self,
        user_id: str,
        profile: dict,
    ) -> dict:
        """
        建立或更新 Profile。

        找不到 User 時會建立；
        已存在時會更新同一個 User。
        """
        allergens = list(
            profile.get("allergens", [])
        )

        other_allergen = (
            profile
            .get("otherAllergen", "")
            .strip()
        )

        if (
            other_allergen
            and other_allergen not in allergens
        ):
            allergens.append(other_allergen)

        # 去除重複值與空字串
        allergens = list(
            dict.fromkeys(
                item.strip()
                for item in allergens
                if isinstance(item, str)
                and item.strip()
            )
        )

        query = """
        MERGE (u:User {user_id: $user_id})

        ON CREATE SET
            u.created_at = datetime()

        SET
            u.name = $name,
            u.gender = $gender,
            u.birthday = $birthday,
            u.email = $email,
            u.line_bound = $line_bound,
            u.skin_type = $skin_type,
            u.allergens = $allergens,
            u.customer_type = $customer_type,
            u.updated_at = datetime()

        RETURN {
            user_id: u.user_id,
            name: u.name,
            gender: u.gender,
            birthday: u.birthday,
            email: u.email,
            lineBound: u.line_bound,
            skinType: u.skin_type,
            allergens: u.allergens,
            otherAllergen: "",
            customerType: u.customer_type
        } AS profile
        """

        parameters = {
            "user_id": user_id,
            "name": profile.get(
                "name",
                "",
            ).strip(),
            "gender": profile.get(
                "gender",
                "",
            ),
            "birthday": profile.get(
                "birthday",
                "",
            ),
            "email": profile.get(
                "email",
                "",
            ).strip().lower(),
            "line_bound": profile.get(
                "lineBound",
                False,
            ),
            "skin_type": profile.get(
                "skinType",
                "",
            ),
            "allergens": allergens,
            "customer_type": profile.get(
                "customerType",
                "",
            ),
        }

        with self.neo4j_driver.session() as session:
            record = session.run(
                query,
                **parameters,
            ).single()

        if record is None:
            raise RuntimeError(
                "Neo4j 沒有回傳 Profile"
            )

        return dict(record["profile"])

    def get_profile(
        self,
        user_id: str,
    ) -> Optional[dict]:
        """依照 user_id 讀取 Profile。"""
        query = """
        MATCH (u:User {user_id: $user_id})

        RETURN {
            user_id: u.user_id,
            name: coalesce(u.name, ""),
            gender: coalesce(u.gender, ""),
            birthday: coalesce(u.birthday, ""),
            email: coalesce(u.email, ""),
            lineBound: coalesce(
                u.line_bound,
                false
            ),
            skinType: coalesce(
                u.skin_type,
                ""
            ),
            allergens: coalesce(
                u.allergens,
                []
            ),
            otherAllergen: "",
            customerType: coalesce(
                u.customer_type,
                ""
            )
        } AS profile
        """

        with self.neo4j_driver.session() as session:
            record = session.run(
                query,
                user_id=user_id,
            ).single()

        if record is None:
            return None

        return dict(record["profile"])

    def close(self) -> None:
        """關閉 Neo4j driver。"""
        self.neo4j_driver.close()


# 建立全域 Repository，供 FastAPI 路由共用
profile_repository = ProfileRepository()
