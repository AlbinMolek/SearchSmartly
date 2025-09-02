import csv
import json
import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Generator
from pathlib import Path
import logging
try:
    import pandas as pd
    HAS_PANDAS = True
except ImportError:
    HAS_PANDAS = False

# Logging setup
logger = logging.getLogger(__name__)


class BaseParser:
    """Base parser class"""
    
    CHUNK_SIZE = 1000  # Process in chunks
    
    def __init__(self):
        self.errors = []
        self.warnings = []
        
    def parse(self, file_path: str) -> Generator[Dict[str, Any], None, None]:
        """Parse file and yield POI data"""
        raise NotImplementedError
    
    def validate_file(self, file_path: str) -> Path:
        """Check file exists"""
        path = Path(file_path)
        
        if not path.exists():
            raise ValueError(f"File not found: {file_path}")
        
        if not path.is_file():
            raise ValueError(f"Not a file: {file_path}")
        
        if path.stat().st_size == 0:
            raise ValueError(f"File is empty: {file_path}")
        
        return path
    
    def validate_poi_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Basic validation"""
        return data


class CSVParser(BaseParser):
    """Fast CSV parser with pandas"""
    
    def parse(self, file_path: str) -> Generator[Dict[str, Any], None, None]:
        """Parse CSV file fast"""
        path = self.validate_file(file_path)
        
        # Use pandas if available
        if HAS_PANDAS:
            yield from self._parse_with_pandas(path)
        else:
            yield from self._parse_with_csv(path)
    
    def _parse_with_pandas(self, path: Path) -> Generator[Dict[str, Any], None, None]:
        """Fast pandas parsing"""
        try:
            # Check file size
            file_size = path.stat().st_size
            
            if file_size > 100 * 1024 * 1024:  # > 100MB, use chunks
                yield from self._parse_pandas_chunked(path)
            else:
                # Read entire file
                df = pd.read_csv(path, encoding='utf-8', dtype=str, na_filter=False)
                yield from self._process_pandas_dataframe(df)
                        
        except Exception as e:
            logger.error(f"Pandas parsing failed: {e}")
            # Fallback to CSV
            yield from self._parse_with_csv(path)
    
    def _parse_pandas_chunked(self, path: Path) -> Generator[Dict[str, Any], None, None]:
        """Process large CSV in chunks"""
        chunk_size = 10000  # 10k rows per chunk
        
        for chunk_df in pd.read_csv(path, encoding='utf-8', dtype=str, na_filter=False, chunksize=chunk_size):
            yield from self._process_pandas_dataframe(chunk_df)
    
    def _process_pandas_dataframe(self, df: 'pd.DataFrame') -> Generator[Dict[str, Any], None, None]:
        """Process DataFrame"""
        # Check headers
        required_fields = {'poi_id', 'poi_name', 'poi_latitude', 'poi_longitude', 'poi_category'}
        missing_fields = required_fields - set(df.columns)
        if missing_fields:
            raise ValueError(f"Missing required fields: {missing_fields}")
        
        # Clean data
        df = df.dropna(subset=['poi_id', 'poi_name'])  # Remove empty fields
        df = df[df['poi_id'].str.strip().astype(bool)]
        df = df[df['poi_name'].str.strip().astype(bool)]
        
        # Map categories
        df['poi_category'] = df['poi_category'].str.lower().str.strip()
        category_map = self._get_category_map()
        df['poi_category'] = df['poi_category'].map(category_map).fillna('other')
        
        # Convert to records
        records = df.to_dict('records')
        
        for record in records:
            try:
                poi_data = {
                    'external_id': record['poi_id'].strip(),
                    'name': record['poi_name'].strip(),
                    'latitude': float(record['poi_latitude']) if record['poi_latitude'] else 0.0,
                    'longitude': float(record['poi_longitude']) if record['poi_longitude'] else 0.0,
                    'category': record['poi_category'],
                    'ratings': self._parse_ratings_fast(record.get('poi_ratings', '')),
                    'description': record.get('poi_description', '').strip() or None
                }
                yield poi_data
                
            except (ValueError, TypeError) as e:
                if len(self.errors) < 10:
                    self.errors.append({'error': str(e)})
    
    def _parse_with_csv(self, path: Path) -> Generator[Dict[str, Any], None, None]:
        """Fallback CSV parsing"""
        with open(path, 'r', encoding='utf-8', buffering=131072) as file:
            reader = csv.DictReader(file)
            
            if not reader.fieldnames:
                raise ValueError("CSV file has no headers")
            
            required_fields = {'poi_id', 'poi_name', 'poi_latitude', 'poi_longitude', 'poi_category'}
            missing_fields = required_fields - set(reader.fieldnames)
            if missing_fields:
                raise ValueError(f"Missing required fields: {missing_fields}")
            
            category_map = self._get_category_map()
            
            for row_num, row in enumerate(reader, start=1):
                try:
                    # Process data directly
                    external_id = row.get('poi_id', '').strip()
                    name = row.get('poi_name', '').strip()
                    
                    if not external_id or not name:
                        continue
                    
                    poi_data = {
                        'external_id': external_id,
                        'name': name,
                        'latitude': float(row.get('poi_latitude', 0)) if row.get('poi_latitude') else 0.0,
                        'longitude': float(row.get('poi_longitude', 0)) if row.get('poi_longitude') else 0.0,
                        'category': category_map.get(row.get('poi_category', '').lower().strip(), 'other'),
                        'ratings': self._parse_ratings_fast(row.get('poi_ratings', '')),
                        'description': row.get('poi_description', '').strip() or None
                    }
                    yield poi_data
                    
                except (ValueError, TypeError) as e:
                    if len(self.errors) < 10:
                        self.errors.append({'row': row_num, 'error': str(e)})
    
    def _get_category_map(self) -> dict:
        """Category mapping"""
        return {
            'restaurant': 'restaurant', 'hotel': 'hotel', 'museum': 'museum',
            'park': 'park', 'shopping': 'shopping', 'attraction': 'attraction',
            'supermarket': 'shopping', 'convenience-store': 'shopping',
            'coffee-shop': 'restaurant', 'fast-food': 'restaurant',
            'pub': 'restaurant', 'bar': 'restaurant', 'cafe': 'restaurant',
            'bus-stop': 'other', 'railway-station': 'other', 'school': 'other',
            'university': 'other', 'kindergarten': 'other', 'hospital': 'other',
            'clinic': 'other', 'pharmacy': 'other', 'doctor': 'other',
            'sports-centre': 'other'
        }
    
    def _parse_ratings_fast(self, ratings_str: str) -> List[float]:
        """Parse ratings"""
        if not ratings_str or ratings_str.strip() in ('', '[]'):
            return []
        try:
            # Quick parsing
            ratings_str = ratings_str.strip('[] "\'')
            if ',' in ratings_str:
                return [float(r.strip()) for r in ratings_str.split(',') if r.strip()]
            else:
                return [float(ratings_str)] if ratings_str else []
        except (ValueError, AttributeError):
            return []
    


class JSONParser(BaseParser):
    def parse(self, file_path: str) -> List[Dict[str, Any]]:
        poi_data = []
        with open(file_path, 'r', encoding='utf-8') as file:
            data = json.load(file)
            if not isinstance(data, list):
                data = [data]
            
            for item in data:
                poi_data.append({
                    'external_id': str(item['id']),
                    'name': item['name'],
                    'latitude': float(item['coordinates']['latitude']),
                    'longitude': float(item['coordinates']['longitude']),
                    'category': self._normalize_category(item['category']),
                    'ratings': item.get('ratings', []),
                    'description': item.get('description')
                })
        return poi_data
    
    def _normalize_category(self, category: str) -> str:
        category = category.lower().strip()
        category_map = {
            'restaurant': 'restaurant',
            'hotel': 'hotel',
            'museum': 'museum',
            'park': 'park',
            'shopping': 'shopping',
            'attraction': 'attraction',
            'supermarket': 'shopping',
            'convenience-store': 'shopping',
            'coffee-shop': 'restaurant',
            'fast-food': 'restaurant',
            'pub': 'restaurant',
            'bar': 'restaurant',
            'cafe': 'restaurant',
            'bus-stop': 'other',
            'railway-station': 'other',
            'school': 'other',
            'university': 'other',
            'kindergarten': 'other',
            'hospital': 'other',
            'clinic': 'other',
            'pharmacy': 'other',
            'doctor': 'other',
            'sports-centre': 'other',
        }
        return category_map.get(category, 'other')


class XMLParser(BaseParser):
    """XML parser with error recovery"""
    
    def parse(self, file_path: str) -> Generator[Dict[str, Any], None, None]:
        """Parse XML file"""
        path = self.validate_file(file_path)
        
        logger.info(f"Starting XML parsing: {file_path}")
        total_elements = 0
        successful_elements = 0
        
        # Fix XML issues
        with open(path, 'r', encoding='utf-8') as file:
            xml_content = file.read()
            # Fix ampersands
            xml_content = xml_content.replace(' & ', ' &amp; ')
            
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError:
            # Try parsing as-is
            tree = ET.parse(file_path)
            root = tree.getroot()
        
        # Support different formats
        elements = (root.findall('.//DATA_RECORD') or 
                   root.findall('.//poi') or 
                   root.findall('.//PointOfInterest'))
        
        for elem_num, poi_elem in enumerate(elements, start=1):
            total_elements += 1
            
            try:
                poi_data = {
                    'external_id': poi_elem.findtext('pid') or poi_elem.findtext('id', ''),
                    'name': poi_elem.findtext('pname') or poi_elem.findtext('name', ''),
                    'latitude': poi_elem.findtext('platitude') or poi_elem.findtext('latitude'),
                    'longitude': poi_elem.findtext('plongitude') or poi_elem.findtext('longitude'),
                    'category': self._normalize_category(
                        poi_elem.findtext('pcategory') or poi_elem.findtext('category', '')
                    ),
                    'ratings': self._parse_ratings(
                        poi_elem.findtext('pratings') or poi_elem.findtext('ratings', '')
                    ),
                    'description': poi_elem.findtext('description')
                }
                
                # Validate data
                validated_data = self.validate_poi_data(poi_data)
                successful_elements += 1
                yield validated_data
                
            except Exception as e:
                logger.warning(f"Error parsing XML element {elem_num}: {e}")
                self.errors.append({'element': elem_num, 'error': str(e)})
        
        logger.info(f"XML parsing complete: {successful_elements}/{total_elements} elements successful")
    
    def _parse_ratings(self, ratings_str: str) -> List[float]:
        if not ratings_str:
            return []
        try:
            ratings = ratings_str.strip('[]').split(',')
            return [float(r.strip()) for r in ratings if r.strip()]
        except (ValueError, AttributeError):
            return []
    
    def _normalize_category(self, category: str) -> str:
        category = category.lower().strip()
        category_map = {
            'restaurant': 'restaurant',
            'hotel': 'hotel',
            'museum': 'museum',
            'park': 'park',
            'shopping': 'shopping',
            'attraction': 'attraction',
            'supermarket': 'shopping',
            'convenience-store': 'shopping',
            'coffee-shop': 'restaurant',
            'fast-food': 'restaurant',
            'pub': 'restaurant',
            'bar': 'restaurant',
            'cafe': 'restaurant',
            'bus-stop': 'other',
            'railway-station': 'other',
            'school': 'other',
            'university': 'other',
            'kindergarten': 'other',
            'hospital': 'other',
            'clinic': 'other',
            'pharmacy': 'other',
            'doctor': 'other',
            'sports-centre': 'other',
        }
        return category_map.get(category, 'other')


def get_parser(file_path: str) -> BaseParser:
    """Get appropriate parser for file type"""
    file_extension = Path(file_path).suffix.lower()
    
    parsers = {
        '.csv': CSVParser,
        '.json': JSONParser,
        '.xml': XMLParser,
    }
    
    parser_class = parsers.get(file_extension)
    if not parser_class:
        raise ValueError(f"Unsupported file format: {file_extension}. Supported formats: {list(parsers.keys())}")
    
    return parser_class()