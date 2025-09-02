from django.core.management.base import BaseCommand, CommandError
from django.db import transaction, connection
from pathlib import Path
import time
import logging
from poi.models import PointOfInterest
from poi.parsers import get_parser

# Logging
logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Import POI data using pandas for maximum speed'
    
    def __init__(self):
        super().__init__()
        self.stats = {
            'total_processed': 0,
            'imported': 0,
            'updated': 0,
            'skipped': 0,
            'errors': 0,
        }
    
    def add_arguments(self, parser):
        parser.add_argument(
            'file_paths',
            nargs='+',
            type=str,
            help='Path(s) to the file(s) to import'
        )
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Clear existing data before importing'
        )
        parser.add_argument(
            '--batch-size',
            type=int,
            default=5000,
            help='Batch size for database operations (default: 5000)'
        )
        parser.add_argument(
            '--use-orm',
            action='store_true',
            help='Use Django ORM instead of pandas to_sql (slower but safer)'
        )
        parser.add_argument(
            '--ultra-fast',
            action='store_true',
            help='Use raw SQL for maximum speed (faster than default pandas, but less safe)'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Validate data without saving to database'
        )
    
    def handle(self, *args, **options):
        start_time = time.time()
        file_paths = options['file_paths']
        clear_data = options.get('clear', False)
        batch_size = options.get('batch_size', 5000)
        dry_run = options.get('dry_run', False)
        ultra_fast = options.get('ultra_fast', False)
        use_orm = options.get('use_orm', False)
        
        # Default to PANDAS-DIRECT mode unless explicitly asked for ORM
        pandas_direct = not use_orm and not ultra_fast
        
        if pandas_direct:
            self.stdout.write(self.style.SUCCESS('PANDAS-DIRECT MODE (DEFAULT) - Maximum speed using pandas to_sql'))
        elif ultra_fast:
            self.stdout.write(self.style.WARNING('ULTRA-FAST MODE - Using raw SQL for maximum speed'))
        elif use_orm:
            self.stdout.write(self.style.WARNING('DJANGO ORM MODE - Slower but safer method'))
        
        if dry_run:
            self.stdout.write(self.style.WARNING('DRY RUN MODE - No data will be saved'))
        
        if clear_data and not dry_run:
            self.stdout.write('Clearing existing data...')
            deleted_count = PointOfInterest.objects.all().delete()[0]
            self.stdout.write(self.style.SUCCESS(f'Cleared {deleted_count} existing records'))
        
        # Process each file
        for file_path in file_paths:
            # Check file extension to determine processing method
            file_ext = Path(file_path).suffix.lower()
            
            if pandas_direct and file_ext == '.csv':
                self._process_file_pandas_direct(file_path, batch_size, dry_run)
            elif ultra_fast:
                self._process_file_ultra_fast(file_path, batch_size, dry_run)
            elif use_orm or file_ext in ['.json', '.xml']:
                # Use ORM for non-CSV files or when explicitly requested
                if pandas_direct and file_ext != '.csv':
                    self.stdout.write(self.style.WARNING(f'File {file_path} is not CSV - using Django ORM instead of PANDAS-DIRECT'))
                self._process_file(file_path, batch_size, dry_run)
            else:
                # Default fallback
                self._process_file(file_path, batch_size, dry_run)
        
        # Print summary
        self._print_summary(start_time)
    
    def _process_file(self, file_path: str, batch_size: int, dry_run: bool):
        """Process a single file"""
        self.stdout.write(f'Processing {file_path}...')
        
        try:
            parser = get_parser(file_path)
            
            # Process data in batches for better performance
            batch = []
            file_stats = {'imported': 0, 'updated': 0, 'skipped': 0, 'errors': 0}
            batch_count = 0
            
            for poi_data in parser.parse(file_path):
                self.stats['total_processed'] += 1
                
                if dry_run:
                    # Just validate, don't save
                    continue
                
                batch.append(poi_data)
                
                # Process batch when it reaches the size limit
                if len(batch) >= batch_size:
                    batch_count += 1
                    batch_stats = self._import_batch(batch)
                    self._update_stats(file_stats, batch_stats)
                    
                    # Show progress every 2500 records for faster processing
                    if self.stats["total_processed"] % 2500 == 0:
                        self.stdout.write(
                            f'  Processed {self.stats["total_processed"]} records...'
                        )
                    
                    batch = []
            
            # Process remaining items
            if batch and not dry_run:
                batch_stats = self._import_batch(batch)
                self._update_stats(file_stats, batch_stats)
            
            # Update global stats
            self._update_stats(self.stats, file_stats)
            
            # Show parser errors if any
            if hasattr(parser, 'errors') and parser.errors:
                self.stdout.write(
                    self.style.WARNING(f'Parser reported {len(parser.errors)} errors')
                )
                for error in parser.errors[:5]:  # Show first 5 errors
                    self.stdout.write(f"  - {error}")
            
            self.stdout.write(
                self.style.SUCCESS(
                    f'Processed {Path(file_path).name}: '
                    f'imported={file_stats["imported"]}, '
                    f'updated={file_stats["updated"]}, '
                    f'errors={file_stats["errors"]}'
                )
            )
            
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error processing {file_path}: {e}')
            )
            self.stats['errors'] += 1
    
    def _update_stats(self, target: dict, source: dict):
        """Update statistics"""
        for key in ['imported', 'updated', 'skipped', 'errors']:
            if key in source:
                target[key] = target.get(key, 0) + source[key]
    
    def _print_summary(self, start_time: float):
        """Print import summary"""
        duration = time.time() - start_time
        
        self.stdout.write('\n' + '=' * 50)
        self.stdout.write(self.style.SUCCESS('IMPORT SUMMARY'))
        self.stdout.write('=' * 50)
        self.stdout.write(f'Total processed: {self.stats["total_processed"]}')
        self.stdout.write(f'Imported: {self.stats["imported"]}')
        self.stdout.write(f'Updated: {self.stats["updated"]}')
        self.stdout.write(f'Errors: {self.stats["errors"]}')
        self.stdout.write(f'Duration: {duration:.2f} seconds')
        
        if self.stats['total_processed'] > 0:
            rate = self.stats['total_processed'] / duration
            self.stdout.write(f'Processing rate: {rate:.0f} POIs/second')
        
        self.stdout.write('=' * 50)
    
    @transaction.atomic
    def _import_batch(self, batch: list) -> dict:
        """Import a batch of POI data efficiently using bulk operations"""
        stats = {'imported': 0, 'updated': 0, 'skipped': 0, 'errors': 0}
        
        # Get all external IDs from batch
        external_ids = [data['external_id'] for data in batch]
        
        # Get existing POIs in one query
        existing_pois = {
            poi.external_id: poi 
            for poi in PointOfInterest.objects.filter(external_id__in=external_ids)
        }
        
        # Separate new and existing POIs
        pois_to_create = []
        pois_to_update = []
        
        for data in batch:
            try:
                external_id = data['external_id']
                
                if external_id in existing_pois:
                    # Update existing POI
                    poi = existing_pois[external_id]
                    poi.name = data['name']
                    poi.latitude = data['latitude']
                    poi.longitude = data['longitude']
                    poi.category = data['category']
                    poi.description = data.get('description')
                    
                    # Handle rating list
                    if data.get('ratings'):
                        poi.set_ratings(data['ratings'])
                    
                    pois_to_update.append(poi)
                    stats['updated'] += 1
                else:
                    # Create new POI
                    poi = PointOfInterest(
                        external_id=external_id,
                        name=data['name'],
                        latitude=data['latitude'],
                        longitude=data['longitude'],
                        category=data['category'],
                        description=data.get('description')
                    )
                    
                    # Handle rating list for new POI
                    if data.get('ratings'):
                        poi.set_ratings(data['ratings'])
                    
                    pois_to_create.append(poi)
                    stats['imported'] += 1
                    
            except Exception as e:
                logger.warning(f'Error processing POI {data.get("external_id", "unknown")}: {e}')
                stats['errors'] += 1
        
        # Bulk create new POIs with larger batch size for speed
        if pois_to_create:
            PointOfInterest.objects.bulk_create(
                pois_to_create, 
                batch_size=1000,
                ignore_conflicts=False
            )
        
        # Bulk update existing POIs with larger batch size (include rating_list field)
        if pois_to_update:
            PointOfInterest.objects.bulk_update(
                pois_to_update, 
                ['name', 'latitude', 'longitude', 'category', 'description', 'rating_list'],
                batch_size=1000
            )
        
        return stats
    
    def _process_file_ultra_fast(self, file_path: str, batch_size: int, dry_run: bool):
        """Ultra-fast processing using raw SQL"""
        self.stdout.write(f'Processing {file_path} with ULTRA-FAST mode...')
        
        try:
            parser = get_parser(file_path)
            
            if dry_run:
                # Just parse and count
                count = sum(1 for _ in parser.parse(file_path))
                self.stats['total_processed'] += count
                return
            
            # Use raw SQL for maximum speed
            with connection.cursor() as cursor:
                # Optimize SQLite for speed
                cursor.execute("PRAGMA synchronous = OFF")
                cursor.execute("PRAGMA journal_mode = MEMORY") 
                cursor.execute("PRAGMA cache_size = 100000")
                cursor.execute("PRAGMA temp_store = MEMORY")
                cursor.execute("PRAGMA locking_mode = EXCLUSIVE")
                
                # Get existing POI external_ids in bulk
                cursor.execute("SELECT external_id FROM poi_pointofinterest")
                existing_ids = {row[0] for row in cursor.fetchall()}
                
                # Prepare batch data
                poi_inserts = []
                poi_updates = []
                rating_inserts = []
                file_stats = {'imported': 0, 'updated': 0, 'errors': 0}
                
                for poi_data in parser.parse(file_path):
                    self.stats['total_processed'] += 1
                    
                    try:
                        external_id = poi_data['external_id']
                        
                        if external_id in existing_ids:
                            # Update existing
                            poi_updates.append((
                                poi_data['name'],
                                float(poi_data['latitude']),
                                float(poi_data['longitude']),
                                poi_data['category'],
                                poi_data.get('description'),
                                external_id
                            ))
                            file_stats['updated'] += 1
                        else:
                            # Insert new
                            poi_inserts.append((
                                external_id,
                                poi_data['name'],
                                float(poi_data['latitude']),
                                float(poi_data['longitude']),
                                poi_data['category'],
                                poi_data.get('description')
                            ))
                            existing_ids.add(external_id)
                            file_stats['imported'] += 1
                        
                        # Process batch when full
                        if len(poi_inserts) + len(poi_updates) >= batch_size:
                            self._execute_ultra_fast_batch(cursor, poi_inserts, poi_updates, rating_inserts)
                            poi_inserts = []
                            poi_updates = []
                            rating_inserts = []
                            
                            if self.stats["total_processed"] % 10000 == 0:
                                self.stdout.write(f'  ULTRA-FAST: Processed {self.stats["total_processed"]} records...')
                    
                    except Exception as e:
                        if len(parser.errors) < 10:
                            parser.errors.append({'error': str(e)})
                        file_stats['errors'] += 1
                
                # Process remaining batch
                if poi_inserts or poi_updates:
                    self._execute_ultra_fast_batch(cursor, poi_inserts, poi_updates, rating_inserts)
                
                # Reset SQLite settings
                cursor.execute("PRAGMA synchronous = NORMAL")
                cursor.execute("PRAGMA journal_mode = DELETE")
                cursor.execute("PRAGMA locking_mode = NORMAL")
            
            # Update global stats
            self._update_stats(self.stats, file_stats)
            
            self.stdout.write(
                self.style.SUCCESS(
                    f'ULTRA-FAST processed {Path(file_path).name}: '
                    f'imported={file_stats["imported"]}, '
                    f'updated={file_stats["updated"]}, '
                    f'errors={file_stats["errors"]}'
                )
            )
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'ULTRA-FAST error processing {file_path}: {e}'))
            self.stats['errors'] += 1
    
    def _execute_ultra_fast_batch(self, cursor, poi_inserts, poi_updates, rating_inserts):
        """Execute raw SQL batch operations"""
        # Bulk insert new POIs
        if poi_inserts:
            cursor.executemany(
                "INSERT INTO poi_pointofinterest (external_id, name, latitude, longitude, category, description) VALUES (?, ?, ?, ?, ?, ?)",
                poi_inserts
            )
        
        # Bulk update existing POIs  
        if poi_updates:
            cursor.executemany(
                "UPDATE poi_pointofinterest SET name=?, latitude=?, longitude=?, category=?, description=? WHERE external_id=?",
                poi_updates
            )
    
    def _process_file_pandas_direct(self, file_path: str, batch_size: int, dry_run: bool):
        """MAXIMUM SPEED: pandas to_sql method - bypasses Django ORM completely"""
        self.stdout.write(f'Processing {file_path} with PANDAS-DIRECT mode...')
        
        try:
            import pandas as pd
            import sqlite3
            from django.conf import settings
            
            if dry_run:
                # Just count rows for dry run
                df = pd.read_csv(file_path, encoding='utf-8', dtype=str, nrows=100)
                total_rows = sum(1 for _ in open(file_path, 'r', encoding='utf-8')) - 1  # -1 for header
                self.stats['total_processed'] += total_rows
                self.stdout.write(f'DRY RUN: Would process {total_rows} records')
                return
            
            # Get database path
            db_path = settings.DATABASES['default']['NAME']
            
            # Read CSV with pandas (super fast)
            self.stdout.write('Reading CSV with pandas...')
            df = pd.read_csv(file_path, encoding='utf-8', dtype=str, na_filter=False)
            
            # Validate required columns
            required_cols = ['poi_id', 'poi_name', 'poi_latitude', 'poi_longitude', 'poi_category']
            missing_cols = set(required_cols) - set(df.columns)
            if missing_cols:
                raise ValueError(f"Missing required columns: {missing_cols}")
            
            # Clean and prepare data super fast with vectorized operations
            self.stdout.write('Preparing data...')
            df = df.dropna(subset=['poi_id', 'poi_name'])
            df = df[df['poi_id'].str.strip().astype(bool)]
            df = df[df['poi_name'].str.strip().astype(bool)]
            
            # Remove duplicates based on external_id to prevent UNIQUE constraint failures
            original_count = len(df)
            df = df.drop_duplicates(subset=['poi_id'], keep='first')
            if len(df) < original_count:
                self.stdout.write(f'Removed {original_count - len(df)} duplicate poi_id entries')
            
            # Map to Django model field names
            df_clean = pd.DataFrame({
                'external_id': df['poi_id'].str.strip(),
                'name': df['poi_name'].str.strip(), 
                'latitude': pd.to_numeric(df['poi_latitude'], errors='coerce').fillna(0.0),
                'longitude': pd.to_numeric(df['poi_longitude'], errors='coerce').fillna(0.0),
                'category': df['poi_category'].str.lower().str.strip().map({
                    'restaurant': 'restaurant', 'hotel': 'hotel', 'museum': 'museum',
                    'park': 'park', 'shopping': 'shopping', 'attraction': 'attraction',
                    'supermarket': 'shopping', 'convenience-store': 'shopping',
                    'coffee-shop': 'restaurant', 'fast-food': 'restaurant',
                    'pub': 'restaurant', 'bar': 'restaurant', 'cafe': 'restaurant',
                    'nature-reserve': 'park', 'bus-stop': 'other', 'beach': 'attraction',
                    'kindergarten': 'other'
                }).fillna('other')
            })
            
            # Handle description column safely
            if 'poi_description' in df.columns:
                df_clean['description'] = df['poi_description'].astype(str).str.strip()
                df_clean.loc[df_clean['description'] == '', 'description'] = None
            else:
                df_clean['description'] = None
            
            # Handle ratings column - convert PostgreSQL array format to JSON
            if 'poi_ratings' in df.columns:
                def parse_ratings(rating_str):
                    if pd.isna(rating_str) or str(rating_str).strip() == '':
                        return None
                    try:
                        # Handle PostgreSQL array format like "{3.0,4.0,3.0,5.0,2.0}"
                        rating_str = str(rating_str).strip()
                        if rating_str.startswith('{') and rating_str.endswith('}'):
                            # Remove braces and split by comma
                            ratings_list = rating_str[1:-1].split(',')
                            ratings_list = [float(r.strip()) for r in ratings_list if r.strip()]
                            return json.dumps(ratings_list) if ratings_list else None
                    except (ValueError, TypeError):
                        pass
                    return None
                
                import json
                df_clean['rating_list'] = df['poi_ratings'].apply(parse_ratings)
            else:
                df_clean['rating_list'] = None
                
            # Add required timestamp fields for Django model
            from datetime import datetime
            current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')
            df_clean['created_at'] = current_time
            df_clean['updated_at'] = current_time
            
            self.stdout.write(f'Prepared {len(df_clean)} records for import')
            
            # Connect directly to SQLite and optimize for speed  
            with sqlite3.connect(db_path) as conn:
                # MAXIMUM SPEED SQLite optimizations
                conn.executescript("""
                    PRAGMA synchronous = OFF;
                    PRAGMA journal_mode = MEMORY;
                    PRAGMA cache_size = -200000;
                    PRAGMA temp_store = MEMORY;
                    PRAGMA locking_mode = EXCLUSIVE;
                """)
                
                # Get existing external_ids to avoid duplicates
                self.stdout.write('Checking for existing records...')
                existing_ids = set()
                cursor = conn.execute("SELECT external_id FROM poi_pointofinterest")
                for row in cursor:
                    existing_ids.add(row[0])
                
                # Filter out existing records
                initial_count = len(df_clean)
                if existing_ids:
                    df_clean = df_clean[~df_clean['external_id'].isin(existing_ids)]
                    filtered_count = initial_count - len(df_clean)
                    if filtered_count > 0:
                        self.stdout.write(f'Skipping {filtered_count} existing records')
                
                if len(df_clean) == 0:
                    self.stdout.write('No new records to import')
                    return
                
                # Disable indexes temporarily for massive speed boost
                self.stdout.write('Temporarily disabling indexes for maximum speed...')
                conn.execute("DROP INDEX IF EXISTS poi_pointofinterest_external_id_7c9e5a4b")
                conn.execute("DROP INDEX IF EXISTS poi_pointofinterest_category_efc7ff83")
                
                # Use pandas to_sql with optimized chunk size for SQLite limits
                self.stdout.write('Writing to database with pandas to_sql...')
                df_clean.to_sql(
                    'poi_pointofinterest', 
                    conn, 
                    if_exists='append',
                    index=False,
                    method='multi',  # Fastest method
                    chunksize=150   # Safe for SQLite variable limit (999/6 columns = 166 max)
                )
                
                # Recreate indexes
                self.stdout.write('Recreating indexes...')
                conn.execute("CREATE INDEX poi_pointofinterest_external_id_7c9e5a4b ON poi_pointofinterest (external_id)")
                conn.execute("CREATE INDEX poi_pointofinterest_category_efc7ff83 ON poi_pointofinterest (category)")
                
                # Restore normal SQLite settings
                conn.executescript("""
                    PRAGMA synchronous = NORMAL;
                    PRAGMA journal_mode = WAL;
                    PRAGMA locking_mode = NORMAL;
                """)
            
            # Update stats
            self.stats['total_processed'] += len(df_clean)
            self.stats['imported'] += len(df_clean)
            
            self.stdout.write(
                self.style.SUCCESS(
                    f'PANDAS-DIRECT imported {len(df_clean)} records from {Path(file_path).name} '
                    f'in maximum speed mode!'
                )
            )
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'PANDAS-DIRECT error processing {file_path}: {e}'))
            self.stats['errors'] += 1