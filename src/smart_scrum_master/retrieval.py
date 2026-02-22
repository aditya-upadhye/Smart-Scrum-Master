"""
This file will be used for retrieving from opensearch for stuff
"""
from smart_scrum_master.environment import Environment

class Retrieval: 
    def __init__(self, opensearch_client, index_name, embedder):
        self.client = opensearch_client
        self.index_name = index_name
        self.embedder = embedder # need an embedder for description search

    def get_chunks_for_ticket_description(self, description: str, filenames: list[str], size=None):
        # generate a query for any chunks about the description
        # description would be in field OR context
        search_size = Environment.OPENSEARCH_SIZE if size is None else size
        
        # Handle empty description
        if not description or not description.strip():
            return []
        
        # Generate embedding
        embeddings = self.embedder.embed_chunks([description])
        if not embeddings or len(embeddings) == 0:
            return []
        
        embedding = embeddings[0]
        query = {
            "query": {
                "bool": {
                "filter": [{"term": {"source_file": str(f)}} for f in filenames],
                "must": {
                    "script_score": {
                    "query": {"match_all": {}},
                    "script": {
                        "source": "cosineSimilarity(params.query_vector, doc[params.field]) + 1.0",
                        "params": {
                        "field": "embedding_vector", # ensure this is "embedding_vector" because that's how it's mapped in index
                        "query_vector": embedding
                        }
                    }
                    }
                }
                }
            },
            "size": search_size # get top 3 chunks
        }

        #query = {
        #    "query": {
        #        "knn": {
        #            "embedding_vector": {
        #                "vector": embedding,
        #                "k": 3,
        #                "filter": {
        #                    "bool": {
        #                        "must": [{"term": {"source_file": str(f)}} for f in filenames]
        #                    }
        #                }
        #            }
        #        }
        #    }
        #}

        # make the opensearch call
        try: 
            data = self.make_opensearch_query(query)
        except Exception as e:
            data = {"hits": {"hits": []}}
        # parse the hits
        all_context = ""
        hits = data.get("hits", {}).get("hits", [])
        for hit in hits:
            all_context = all_context + hit['_source']['text']
        return all_context

    def get_chunks_for_ticket_num(self, ticket_num, filenames: list[str], size=3):
        # generate a query for any chunks with ticket_num in metadata
        query = {"query": {"bool": {"filter": [{"term": 
                {"source_file": str(f)}} for f in filenames]}}, "size": size} # assuming ticket_id is metadata name and values are indexed as strings
        query["query"]["bool"]["filter"].append({"term": {"ticket_id": str(ticket_num)}})
        # make the opensearch call
        data = self.make_opensearch_query(query)
        # parse the hits
        all_context = ""
        hits = data.get("hits", {}).get("hits", [])
        for hit in hits:
            all_context = all_context + hit['_source']['text']
        return all_context
    
    def get_chunks_for_update_ticket(self, ticket_num, description, filenames: list[str]):
        # get the metadata query tickets
        all_context = ""
        query = {"query": {"bool": {"filter": [{"term": 
                {"source_file": str(f)}} for f in filenames]}}, "size": 3} # assuming ticket_id is metadata name and values are indexed as strings
        query["query"]["bool"]["filter"].append({"term": {"ticket_id": str(ticket_num)}})
        # make the opensearch call
        data = self.make_opensearch_query(query)
        # parse the hits
        hits = data.get("hits", {}).get("hits", [])
        for hit in hits:
            all_context = all_context + hit['_source']['text']
        # condition for how much we got
        if len(hits) < 2:
            more_context = self.get_chunks_for_ticket_description(description, filenames, size=2)
            all_context = all_context + more_context
        return all_context

    def make_opensearch_query(self, query):
        if not self.client.indices.exists(index=self.index_name):
            # Return an empty result structure — NOT a list — so callers can safely call .get()
            return {"hits": {"hits": [], "total": {"value": 0}}}
        return self.client.search(index=self.index_name, body=query)