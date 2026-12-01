"""MongoDB repository for versioned AI analysis artifacts only."""
import os
from datetime import datetime, timezone

class AnalysisArtifactStore:
    ALLOWED = {"resume_extractions", "jd_extraction_runs", "candidate_skill_evidence",
               "match_explanations", "agent_execution_artifacts"}
    def __init__(self, database=None):
        if database is None:
            uri = os.getenv("MONGODB_URI", "")
            name = os.getenv("MONGODB_DATABASE", "recru_agent")
            if not uri: raise RuntimeError("MongoDB is not configured. Set MONGODB_URI before enabling analysis artifacts.")
            from pymongo import MongoClient
            self._client = MongoClient(uri, serverSelectionTimeoutMS=5000, tls=True)
            database = self._client[name]
        else:
            self._client = None
        self.database = database
    def put(self, collection: str, *, entity_type: str, entity_id: str,
            schema_version: str, payload: dict, source_reference: str = "",
            retention_class: str = "standard"):
        if collection not in self.ALLOWED: raise ValueError("Collection is not an approved analysis-artifact collection.")
        if not entity_type or not entity_id or not schema_version: raise ValueError("Canonical entity reference and schema version are required.")
        document = {"schema_version": schema_version, "postgres_entity_type": entity_type,
            "postgres_entity_id": str(entity_id), "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc), "source_reference": source_reference,
            "retention_class": retention_class, "payload": payload}
        result = self.database[collection].insert_one(document)
        return str(result.inserted_id)
