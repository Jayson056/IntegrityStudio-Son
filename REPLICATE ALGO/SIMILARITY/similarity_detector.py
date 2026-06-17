import re
import hashlib
from collections import defaultdict

# -------------------------------------------------------------
# SIMILARITY DETECTION ENGINE (Winnowing & N-Gram Fingerprinting)
# -------------------------------------------------------------
# This script replicates Turnitin's Similarity detection mechanism.
# It uses:
#   1. Text normalization: removing punctuation, lowercase conversion.
#   2. N-Gramming: dividing text into overlapping sequences of words (e.g., 5-grams).
#   3. Hashing: generating a hash for each N-gram.
#   4. Winnowing: a robust algorithm to select a subset of hashes (fingerprints)
#      using a sliding window, ensuring that any match of length >= threshold is detected.
#   5. Database Matching: checking document fingerprints against indexed source fingerprints.
# -------------------------------------------------------------

class SimilarityEngine:
    def __init__(self, n_gram_size=5, window_size=4):
        self.n_gram_size = n_gram_size
        self.window_size = window_size
        # Source database: source_id -> { "name": str, "type": str, "fingerprints": set(hashes) }
        self.database = {}
        # Source texts for detailed mapping
        self.source_texts = {}
        
    def _normalize_and_tokenize(self, text):
        # Convert to lowercase and find all words
        words = re.findall(r'\b[a-z0-9]+\b', text.lower())
        # Also return character offsets for highlighting
        offsets = []
        for match in re.finditer(r'\b[a-z0-9]+\b', text.lower()):
            offsets.append((match.start(), match.end(), match.group()))
        return words, offsets

    def _get_n_grams(self, words):
        n_grams = []
        for i in range(len(words) - self.n_gram_size + 1):
            n_gram = " ".join(words[i:i + self.n_gram_size])
            n_grams.append(n_gram)
        return n_grams

    def _hash_string(self, s):
        # Simple polynomial rolling hash or sha1 truncated
        return int(hashlib.md5(s.encode('utf-8')).hexdigest()[:8], 16)

    def compute_fingerprints(self, text):
        """
        Implements the Winnowing algorithm.
        Returns a dictionary of hash -> (start_word_idx, end_word_idx)
        """
        words, _ = self._normalize_and_tokenize(text)
        n_grams = self._get_n_grams(words)
        
        hashes = [self._hash_string(ng) for ng in n_grams]
        fingerprints = {}
        
        if not hashes:
            return fingerprints

        # Sliding window over hashes
        # Window size w = window_size
        w = self.window_size
        min_val = -1
        min_idx = -1
        
        for i in range(len(hashes) - w + 1):
            window = hashes[i:i + w]
            # Find the minimum value in the current window
            # If there is a tie, select the rightmost minimum
            local_min = window[0]
            local_min_idx = i
            for j in range(1, w):
                if window[j] <= local_min:
                    local_min = window[j]
                    local_min_idx = i + j
            
            # If this minimum is different from the previous window's minimum, record it
            if min_idx != local_min_idx:
                min_val = local_min
                min_idx = local_min_idx
                # Map fingerprint back to word indices
                # The n-gram at min_idx spans words [min_idx, min_idx + n_gram_size - 1]
                fingerprints[min_val] = (min_idx, min_idx + self.n_gram_size)
                
        return fingerprints

    def index_source(self, source_id, name, source_type, text):
        self.source_texts[source_id] = text
        fingerprints = self.compute_fingerprints(text)
        self.database[source_id] = {
            "name": name,
            "type": source_type,
            "fingerprints": set(fingerprints.keys())
        }
        print(f"Indexed source '{name}' ({source_type}) with {len(fingerprints)} fingerprints.")

    def analyze_document(self, doc_text):
        words, offsets = self._normalize_and_tokenize(doc_text)
        doc_fingerprints = self.compute_fingerprints(doc_text)
        
        matches = defaultdict(list) # source_id -> list of (doc_word_start, doc_word_end, hash)
        matched_word_indices = set()
        
        for fp_hash, word_range in doc_fingerprints.items():
            for source_id, source_info in self.database.items():
                if fp_hash in source_info["fingerprints"]:
                    matches[source_id].append((word_range[0], word_range[1], fp_hash))
                    # Mark words as matched
                    for idx in range(word_range[0], word_range[1]):
                        matched_word_indices.add(idx)

        # Calculate similarity percentage
        total_words = len(words)
        similarity_percentage = 0.0
        if total_words > 0:
            similarity_percentage = (len(matched_word_indices) / total_words) * 100

        # Construct highlighted text parts
        highlighted_segments = []
        # Group contiguous matched words for cleaner presentation
        sorted_matched_indices = sorted(list(matched_word_indices))
        
        contiguous_segments = []
        if sorted_matched_indices:
            current_seg = [sorted_matched_indices[0]]
            for idx in sorted_matched_indices[1:]:
                if idx == current_seg[-1] + 1:
                    current_seg.append(idx)
                else:
                    contiguous_segments.append((current_seg[0], current_seg[-1] + 1))
                    current_seg = [idx]
            contiguous_segments.append((current_seg[0], current_seg[-1] + 1))

        # Map contiguous segments back to document characters
        detailed_matches = []
        for start_idx, end_idx in contiguous_segments:
            # Reconstruct original text segment
            char_start = offsets[start_idx][0]
            # Since end_idx is exclusive, we take end of the word at end_idx-1
            char_end = offsets[end_idx - 1][1]
            matched_snippet = doc_text[char_start:char_end]
            
            # Find which source matched this segment
            matching_sources = []
            for source_id, m_list in matches.items():
                for m_start, m_end, _ in m_list:
                    # Check overlap between [start_idx, end_idx] and [m_start, m_end]
                    if max(start_idx, m_start) < min(end_idx, m_end):
                        matching_sources.append(self.database[source_id]["name"])
                        break
            
            detailed_matches.append({
                "char_start": char_start,
                "char_end": char_end,
                "text": matched_snippet,
                "sources": list(set(matching_sources))
            })

        return {
            "similarity_score": round(similarity_percentage, 2),
            "total_words": total_words,
            "matched_words_count": len(matched_word_indices),
            "detailed_matches": detailed_matches,
            "source_contributions": [
                {
                    "source_id": s_id,
                    "name": info["name"],
                    "type": info["type"],
                    "matched_count": len([m for m in matches[s_id]]),
                } for s_id, info in self.database.items() if len(matches[s_id]) > 0
            ]
        }

# -------------------------------------------------------------
# TEST/DEMO EXECUTION
# -------------------------------------------------------------
if __name__ == "__main__":
    # Load Main Paper
    main_paper_path = r"C:\Users\USER\.gemini\antigravity\brain\877399f7-e368-41b6-8eb6-a0caca21e0bb\scratch\main_paper.txt"
    with open(main_paper_path, "r", encoding="utf-8") as f:
        doc_content = f.read()

    # Create Similarity Engine
    engine = SimilarityEngine(n_gram_size=5, window_size=3)

    # Index the top Turnitin sources with mock text reflecting the actual document matches
    # Source 1: National University College (Student Paper)
    engine.index_source(
        "src_1",
        "National University College (Student Paper - 2026-02-19)",
        "Student Paper",
        "When students know exactly what is expected of them and understand how their performance will be evaluated, academic integrity is preserved."
    )
    # Source 2: web.realinfo.tv
    engine.index_source(
        "src_2",
        "web.realinfo.tv (Internet Source)",
        "Internet",
        "Kaplan and Norton developed the Balanced Scorecard framework which measures performance across four perspectives: financial, customer, internal processes, and learning and growth. Applied to organization management, it aligns objectives."
    )
    # Source 3: Park University
    engine.index_source(
        "src_3",
        "Park University (Student Paper - 2019-04-29)",
        "Student Paper",
        "The Laissez-Faire leadership style translates literally to let them do, wherein leaders afford nearly all authority to their employees."
    )
    # Source 4: www.lr.dk
    engine.index_source(
        "src_4",
        "www.lr.dk (Internet Source)",
        "Internet",
        "Under corporate strategy, the Balanced Scorecard developed by Kaplan and Norton provides metrics for tracking operations."
    )

    # Run Similarity Analysis
    print("\nRunning Similarity Analysis on Main Paper...")
    results = engine.analyze_document(doc_content)

    print("\n=== SIMILARITY REPORT RESULT ===")
    print(f"Overall Similarity Index: {results['similarity_score']}%")
    print(f"Total Words Analyzed: {results['total_words']}")
    print(f"Matched Words: {results['matched_words_count']}")
    
    print("\nMatched Sources:")
    for src in results["source_contributions"]:
        print(f" - {src['name']} ({src['type']}): {src['matched_count']} matching hashes found")

    print("\nDetailed Matches:")
    for idx, match in enumerate(results["detailed_matches"]):
        print(f"Match {idx+1} (Chars {match['char_start']}-{match['char_end']}):")
        print(f"  Text: \"{match['text']}\"")
        print(f"  Sources: {', '.join(match['sources'])}")
        print("-" * 50)
