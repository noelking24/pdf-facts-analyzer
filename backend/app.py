import json
from fastapi import FastAPI, File, UploadFile, Form
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import os
from datetime import datetime
from typing import List, Optional, Dict, Tuple
from pydantic import BaseModel
from PyPDF2 import PdfReader
import re

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"], # vite and react dev servers
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

class Pointer(BaseModel):
    text: str


def extract_pages_text(file_path: str) -> List[str]:
    reader = PdfReader(file_path)
    pages = []
    for p in reader.pages:
        try:
            t = p.extract_text() or ""
        except Exception:
            t = ""
        pages.append(t)
    return pages

def extract_parties_from_by_and_between(text: str) -> Dict:
    """Extract both parties from 'by and between' clauses and classify as vendor/customer"""
    pattern = r'by\s+and\s+between\s+([A-Z][A-Za-z\s&,\.]+(?:LLC|Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|Holdings|WorkPro)\.?)\s+and\s+(?:the\s+)?([A-Z][A-Za-z\s&,\.]+(?:LLC|Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|Holdings|STATE\s+OF\s+[A-Z]+)\.?)'
    
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        party1 = match.group(1).strip()
        party2 = match.group(2).strip()
        
        # Classify parties - government entities are typically customers
        if 'STATE OF' in party2.upper() or 'DEPARTMENT' in party2.upper():
            vendor = party1
            customer = party2
        else:
            # Default: first party is vendor, second is customer
            vendor = party1
            customer = party2
            
        return {
            "vendor": vendor,
            "customer": customer,
            "full_clause": match.group(0).strip()
        }
    return {}

def find_snippets_for_pointer(pointer: str, pages: List[str], context_chars: int = 150):
    """
    Advanced fact extraction with document structure awareness and semantic matching
    """
    matches = []
    low = pointer.lower().strip()
    
    # Document structure patterns
    header_patterns = [
        r'^[A-Z\s]{3,}:?\s*$',  # All caps headers
        r'^\d+\.\s+[A-Z][^.]*$',  # Numbered sections
        r'^[A-Z][^.]*:$'  # Title case with colon
    ]
    
    # Enhanced semantic categories with business context
    semantic_categories = {
        'dates': {
            'triggers': ['date', 'when', 'time', 'effective', 'expiry', 'due', 'signed', 'executed', 'valid', 'day', 'term'],
            'patterns': [
                r'(?:effective|execution|expiry|due|signed|dated|valid)\s+(?:date|on|from)?\s*:?\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})',
                r'(?:effective|execution|expiry|due|signed|dated|valid)\s+(?:date|on|from)?\s*:?\s*(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{2,4})',
                r'(?:this|dated)\s+(\d{1,2}(?:st|nd|rd|th)?\s+day\s+of\s+\w+,?\s+\d{2,4})',
                r'(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})(?=\s*(?:to|until|\-|\s+and))',
                r'(?:from|between)\s+(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})',
                r'\b\d{1,2}[\/\-•]\d{1,2}[\/\-•]\d{2,4}\b',
                r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{2,4}\b',
                r'\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{2,4}\b',
                r'\b\d{1,2}(?:st|nd|rd|th)?\s+day\s+of\s+\w+,?\s+\d{2,4}\b',
                r'\b\d{4}-\d{2}-\d{2}\b',
                r'this\s+\d{1,2}(?:st|nd|rd|th)?\s+day\s+of\s+\w+,?\s+\d{2,4}',
                r'dated\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{2,4}',
                r'\b\d{1,2}[•\*\.\-]\s*day\s+of\s+\w+,?\s+\d{2,4}\b'
            ],
            'context_boost': ['agreement', 'contract', 'term', 'period', 'validity']
        },
        
        'monetary': {
            'triggers': ['total', 'amount', 'value', 'price', 'cost', 'fee', 'payment', 'sum', 'consideration'],
            'patterns': [
                r'(?:total|amount|value|price|cost|fee|sum|consideration)\s*(?:of|is|:)?\s*(?:rs\.?|inr|₹|\$|usd)?\s*([\d,]+(?:\.\d{2})?)',
                r'(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d{2})?)',
                r'\$\s*([\d,]+(?:\.\d{2})?)',
                r'(?:pay|payment|amount)\s+(?:of\s+)?(?:rs\.?|inr|₹|\$)?\s*([\d,]+(?:\.\d{2})?)',
                r'([\d,]+(?:\.\d{2})?)\s*(?:rs\.?|inr|₹|\$|dollars?|rupees?)'
            ],
            'context_boost': ['contract', 'invoice', 'bill', 'payment', 'consideration']
        },

        'vendor': {
            'triggers': ['vendor', 'supplier', 'contractor'],
            'patterns': [
                r'by\s+and\s+between\s+([A-Z][A-Za-z\s&,\.]+(?:LLC|Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|Holdings|WorkPro)\.?)\s+and\s+(?:the\s+)?[A-Z][A-Za-z\s&,\.]+(?:LLC|Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|Holdings|STATE\s+OF\s+[A-Z]+)\.?'
            ],
            'context_boost': ['agreement', 'contract', 'lease']
        },

        'customer': {
            'triggers': ['customer', 'client', 'buyer'],
            'patterns': [
                r'by\s+and\s+between\s+[A-Z][A-Za-z\s&,\.]+(?:LLC|Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|Holdings|WorkPro)\.?\s+and\s+(?:the\s+)?([A-Z][A-Za-z\s&,\.]+(?:LLC|Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|Holdings|STATE\s+OF\s+[A-Z]+)\.?)'
            ],
            'context_boost': ['agreement', 'contract', 'lease']
        },
        
        'parties': {
            'triggers': ['who', 'party', 'parties', 'by', 'between', 'company', 'organization', 'signed', 'signatory',],
            'patterns': [
                r'(?:between|party|parties)\s+([A-Z][a-zA-Z\s&,]+(?:Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|LLC)\.?)',
                r'(?:signed\s+by|signatory|authorized\s+by)\s*:?\s*([A-Z][a-zA-Z\s\.]+)',
                r'([A-Z][a-zA-Z\s&,]+(?:Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|LLC)\.?)(?:\s+(?:and|&)\s+([A-Z][a-zA-Z\s&,]+(?:Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|LLC)\.?))?',
                r'(?:for\s+and\s+on\s+behalf\s+of|representing)\s+([A-Z][a-zA-Z\s&,]+)',
                # "by and between X and Y" pattern
                r'(?:by\s+and\s+between|between)\s+([A-Z][A-Za-z\s&,\.]+(?:LLC|Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|Holdings)\.?)\s+and\s+(?:the\s+)?([A-Z][A-Za-z\s&,\.]+(?:LLC|Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|Holdings|STATE\s+OF\s+[A-Z]+)\.?)',
                # Individual company patterns
                r'([A-Z][A-Za-z\s&,\.]+(?:LLC|Ltd|Limited|Inc|Corporation|Corp|Company|Co\.|Pvt|Private|Holdings)\.?)',
                r'(STATE\s+OF\s+[A-Z]+)',
                r'(Department\s+of\s+[A-Za-z\s&,\.]+)'
            ],
            'context_boost': ['agreement', 'contract', 'witness', 'signature']
        },
        
        'contact': {
            'triggers': ['contact', 'phone', 'email', 'address', 'mobile', 'telephone'],
            'patterns': [
                r'(?:phone|tel|mobile|contact)\s*:?\s*([\+]?[\d\s\-\(\)]{10,})',
                r'(?:email|e-mail)\s*:?\s*([\w\.-]+@[\w\.-]+\.\w+)',
                r'(?:address)\s*:?\s*([A-Za-z0-9\s,\-\.#]+(?:\d{5,6})?)',
                r'([\w\.-]+@[\w\.-]+\.\w+)',
                r'(\+?[\d\s\-\(\)]{10,})'
            ],
            'context_boost': ['office', 'registered', 'correspondence', 'headquarters']
        },
        
        'terms': {
            'triggers': ['term', 'duration', 'period', 'validity', 'tenure', 'timeline'],
            'patterns': [
                r'(?:term|duration|period|validity|tenure)\s*(?:of|is|:)?\s*(\d+\s*(?:years?|months?|days?|weeks?))',
                r'(?:for\s+a\s+period\s+of|valid\s+for)\s+(\d+\s*(?:years?|months?|days?|weeks?))',
                r'(\d+)\s*(?:year|month|day|week)\s*(?:term|period|duration)'
            ],
            'context_boost': ['contract', 'agreement', 'lease', 'employment']
        },
        
        'legal': {
            'triggers': ['governing', 'jurisdiction', 'law', 'court', 'dispute', 'arbitration'],
            'patterns': [
                r'(?:governing\s+law|jurisdiction|subject\s+to)\s*:?\s*([A-Za-z\s,]+(?:law|court|act))',
                r'(?:disputes|arbitration)\s+(?:shall\s+be|under)\s+([A-Za-z\s,]+)',
                r'(?:courts?\s+of|jurisdiction\s+of)\s+([A-Za-z\s,]+)'
            ],
            'context_boost': ['agreement', 'contract', 'legal', 'binding']
        }
    }
    
    # Determine query category
    query_category = None
    max_trigger_count = 0
    
    for category, config in semantic_categories.items():
        trigger_count = sum(1 for trigger in config['triggers'] if trigger in low)
        if trigger_count > max_trigger_count:
            max_trigger_count = trigger_count
            query_category = category
    
    # Process each page
    for i, page_text in enumerate(pages):
        if not page_text.strip():
            continue
            
        pt = page_text.strip()
        lc = pt.lower()
        
        # Document structure analysis
        lines = pt.split('\n')
        structured_sections = {}
        current_section = "general"
        
        for line_idx, line in enumerate(lines):
            line_clean = line.strip()
            if not line_clean:
                continue
                
            # Detect section headers
            is_header = any(re.match(pattern, line_clean) for pattern in header_patterns)
            if is_header:
                current_section = line_clean.lower()
                structured_sections[current_section] = []
            else:
                if current_section not in structured_sections:
                    structured_sections[current_section] = []
                structured_sections[current_section].append((line_idx, line_clean))
        
        # Category-specific extraction
        if query_category and query_category in semantic_categories:
            config = semantic_categories[query_category]
            
            for pattern in config['patterns']:
                for match in re.finditer(pattern, pt, re.IGNORECASE | re.MULTILINE):
                    # Context analysis
                    start_pos = max(0, match.start() - context_chars)
                    end_pos = min(len(pt), match.end() + context_chars)
                    context = pt[start_pos:end_pos].lower()
                    
                    # Calculate relevance score
                    relevance_score = 0
                    
                    # Boost for context keywords
                    for boost_word in config['context_boost']:
                        if boost_word in context:
                            relevance_score += 2
                    
                    # Boost for trigger words in vicinity
                    for trigger in config['triggers']:
                        if trigger in context:
                            relevance_score += 1
                    
                    # Boost for structured sections
                    for section_name in structured_sections:
                        if any(trigger in section_name for trigger in config['triggers']):
                            relevance_score += 3
                    
                    # Only include high-relevance matches
                    if relevance_score >= 2:
                        extracted_value = match.group(1) if match.groups() else match.group(0)
                        
                        # Enhanced party extraction for "by and between" clauses
                        if query_category == 'parties' and 'by and between' in context:
                            party_info = extract_parties_from_by_and_between(pt[start_pos:end_pos])
                            if party_info:
                                if 'vendor' in low:
                                    extracted_value = party_info['vendor']
                                elif 'customer' in low:
                                    extracted_value = party_info['customer']
                                else:
                                    extracted_value = f"Vendor: {party_info['vendor']}, Customer: {party_info['customer']}"
                        
                        matches.append({
                            "page": i + 1,
                            "start": match.start(),
                            "end": match.end(),
                            "snippet": pt[start_pos:end_pos].strip(),
                            "extracted_value": extracted_value.strip(),
                            "relevance_score": relevance_score,
                            "rationale": f"Found {query_category} with relevance score {relevance_score} on page {i+1}"
                        })
        
        # Fallback: Advanced keyword matching with proximity analysis
        else:
            keywords = extract_meaningful_keywords(pointer)
            if keywords:
                # Find keyword clusters (keywords appearing close together)
                keyword_positions = []
                for keyword in keywords:
                    for match in re.finditer(r'\b' + re.escape(keyword) + r'\b', lc):
                        keyword_positions.append((match.start(), match.end(), keyword))
                
                # Group nearby keywords
                clusters = group_nearby_positions(keyword_positions, max_distance=100)
                
                for cluster in clusters:
                    if len(cluster) >= 2:  # At least 2 keywords in proximity
                        start_pos = min(pos[0] for pos in cluster) - context_chars
                        end_pos = max(pos[1] for pos in cluster) + context_chars
                        start_pos = max(0, start_pos)
                        end_pos = min(len(pt), end_pos)
                        
                        snippet = pt[start_pos:end_pos].strip()
                        keyword_list = [pos[2] for pos in cluster]
                        
                        matches.append({
                            "page": i + 1,
                            "start": start_pos,
                            "end": end_pos,
                            "snippet": snippet,
                            "extracted_value": "",
                            "relevance_score": len(cluster),
                            "rationale": f"Found keyword cluster: {', '.join(keyword_list)} on page {i+1}"
                        })
    
    # Post-processing: Remove duplicates and rank by relevance
    matches = remove_overlapping_matches(matches)
    matches.sort(key=lambda x: x.get('relevance_score', 0), reverse=True)
    
    # Return top 3 most relevant matches
    top_matches = matches[:3] if matches else [{
        "page": None,
        "start": None,
        "end": None,
        "snippet": "",
        "extracted_value": "",
        "relevance_score": 0,
        "rationale": "No relevant information found. Document may not contain this information or may need different keywords."
    }]
    
    return top_matches

def extract_meaningful_keywords(text: str) -> List[str]:
    """Extract meaningful keywords excluding common stopwords"""
    stopwords = {'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be', 'been', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might', 'must', 'can', 'shall', 'this', 'that', 'these', 'those', 'a', 'an'}
    
    words = re.findall(r'\b[a-zA-Z]{3,}\b', text.lower())
    return [word for word in words if word not in stopwords and len(word) > 2]

def group_nearby_positions(positions: List[Tuple[int, int, str]], max_distance: int = 100) -> List[List[Tuple[int, int, str]]]:
    """Group keyword positions that are close to each other"""
    if not positions:
        return []
    
    positions.sort(key=lambda x: x[0])
    clusters = []
    current_cluster = [positions[0]]
    
    for pos in positions[1:]:
        if pos[0] - current_cluster[-1][1] <= max_distance:
            current_cluster.append(pos)
        else:
            clusters.append(current_cluster)
            current_cluster = [pos]
    
    clusters.append(current_cluster)
    return clusters

def remove_overlapping_matches(matches: List[Dict]) -> List[Dict]:
    """Remove overlapping matches, keeping the one with higher relevance score"""
    if not matches:
        return matches
    
    matches.sort(key=lambda x: (x.get('page', 0), x.get('start', 0)))
    filtered = []
    
    for match in matches:
        is_overlapping = False
        for existing in filtered:
            if (match.get('page') == existing.get('page') and 
                match.get('start', 0) < existing.get('end', 0) and 
                match.get('end', 0) > existing.get('start', 0)):
                
                # Keep the one with higher relevance score
                if match.get('relevance_score', 0) > existing.get('relevance_score', 0):
                    filtered.remove(existing)
                    filtered.append(match)
                is_overlapping = True
                break
        
        if not is_overlapping:
            filtered.append(match)
    
    return filtered





@app.post("/analyze")
async def analyze(pdf: UploadFile = File(...), pointers: str = Form(...)):
    """
    pointers: JSON-encoded array of strings submitted as form field (pointers)
    Example: '['List all dates', 'Who signed?', 'Total contract value?']'
    """
    try:
        import json
        ptrs_raw = json.loads(pointers)
        if not isinstance(ptrs_raw, list):
            return JSONResponse(status_code=400, content={"error": "pointers must be a JSON array of strings"})
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": f"Invalid pointers JSON: {e}"})


    # Save file locally
    filename = pdf.filename or "uploaded.pdf"
    save_path = os.path.join(UPLOAD_DIR, filename)
    with open(save_path, "wb") as f:
        f.write(await pdf.read())


    pages = extract_pages_text(save_path)


    results = {}
    for p in ptrs_raw:
        key = p if isinstance(p, str) else str(p)
        matches = find_snippets_for_pointer(key, pages)
        results[key] = matches


    return {"file": filename, "pages": len(pages), "results": results}

@app.post("/analyze-with-json")
async def analyze_with_json(pdf: UploadFile = File(...), pointers_file: UploadFile = File(...)):
    """
    Analyze PDF with pointers from uploaded JSON file
    """
    try:
        # Read and parse JSON file
        json_content = await pointers_file.read()
        ptrs_raw = json.loads(json_content.decode('utf-8'))
        if not isinstance(ptrs_raw, list):
            return JSONResponse(status_code=400, content={"error": "JSON file must contain an array of strings"})
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": f"Invalid JSON file: {e}"})

    # Save PDF file locally
    filename = pdf.filename or "uploaded.pdf"
    save_path = os.path.join(UPLOAD_DIR, filename)
    with open(save_path, "wb") as f:
        f.write(await pdf.read())

    pages = extract_pages_text(save_path)

    results = {}
    for p in ptrs_raw:
        key = p if isinstance(p, str) else str(p)
        matches = find_snippets_for_pointer(key, pages)
        results[key] = matches

    return {"file": filename, "pages": len(pages), "results": results}
