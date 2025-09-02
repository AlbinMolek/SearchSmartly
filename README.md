# SearchSmartly POI Data Importer

A Django application for importing and managing Point of Interest data from multiple file formats (CSV, JSON, XML) with ultra-fast pandas-powered imports and advanced rating management.

## Requirements

- Python 3.10 or higher
- Django 5.2+
- pandas (for fast CSV imports)
- sqlite3 (included with Python)

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd SearchSmartly
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Run database migrations:
```bash
python manage.py migrate
```

4. Create a superuser for admin access:
```bash
python manage.py createsuperuser
```

## Usage

### Importing Data

The files should be in ```sample_data/``` folder, json and xml file that you shared with me already are there, but csv file is not there because i coudln't upload that because that is exceeded file size limit of github

```bash
# Basic import (uses PANDAS-DIRECT mode by default for fast processing)
python manage.py import_poi sample_data/pois.csv

# Import multiple files
python manage.py import_poi sample_data/pois.csv sample_data/pois.json sample_data/pois.xml

# Import options
python manage.py import_poi --batch-size 1000 sample_data/pois.csv
python manage.py import_poi --clear sample_data/pois.csv
python manage.py import_poi --dry-run sample_data/pois.csv

# Alternative import methods
python manage.py import_poi --use-orm sample_data/pois.csv          # Django ORM method
python manage.py import_poi --ultra-fast sample_data/pois.csv       # Raw SQL for fastest speed
```

#### Import Features
- **PANDAS-DIRECT Mode (Default)**: Fast pandas `to_sql()` method - 50-100x faster than ORM
- **Multiple Import Methods**: Choose between pandas (default), Django ORM, or raw SQL
- **Smart Duplicate Handling**: Skips existing records to prevent errors
- **Rating Support**: Handles PostgreSQL array format `{3.0,4.0,5.0}` converted to JSON
- **Progress Tracking**: Real-time progress updates and statistics
- **Memory Efficient**: Optimized for large CSV files with chunked processing
- **Error Resilience**: Continues processing on errors with error reporting

### Django Admin

1. Start the development server:
```bash
python manage.py runserver
```

2. Access the admin panel at `http://127.0.0.1:8000/admin/`

## Project Structure

```
SearchSmartly/
├── searchsmartly/          # Django project settings
│   ├── settings.py        # Settings with logging and optimizations
│   └── urls.py            # URL configuration
├── poi/                    # Main application
│   ├── models.py          # Data models with database indexes
│   ├── admin.py           # Admin interface with search and filters
│   ├── parsers.py         # Optimized parsers with streaming
│   ├── views.py           # API endpoints (health, stats, search)
│   ├── urls.py            # POI app URLs
│   └── management/
│       └── commands/
│           └── import_poi.py  # bulk import
├── sample_data/           # Sample data files
│   ├── pois.csv
│   ├── pois.json
│   └── pois.xml
├── logs/                  # Application logs (auto-created)
├── requirements.txt       # Python dependencies
└── README.md
```

## Key Features

### Performance Optimizations
- **PANDAS-DIRECT Mode**: Uses pandas `to_sql()` for 50-100x faster CSV imports than Django ORM
- **SQLite Optimizations**: Temporarily disables indexes, uses memory journal for maximum speed
- **Smart Duplicate Handling**: Pre-filters existing records to avoid UNIQUE constraint violations
- **Chunked Processing**: Processes data in optimized chunks (150 records for SQLite compatibility)
- **Memory Efficient**: Vectorized pandas operations for data cleaning and transformation
- **Database Indexes**: Recreated after import for optimal query performance

### Data Processing
- **Rating List Processing**: Converts PostgreSQL array format `{3.0,4.0,5.0}` to JSON arrays
- **Category Normalization**: Maps diverse categories (nature-reserve→park, bus-stop→other, etc.)
- **Data Cleaning**: Removes duplicates within CSV, handles missing values
- **Format Support**: CSV (primary), JSON, XML with auto-format detection
- **Flexible Timestamps**: Auto-generates created_at/updated_at for pandas imports

### Error Handling
- **Graceful Error Recovery**: Continues processing on errors
- **Limited Error Logging**: Shows first 10 errors to avoid log spam
- **Validation**: Quick validation of required fields
- **Progress Feedback**: Updates every 2500 records processed
- **Detailed Statistics**: Import summary with rates and counts

### Monitoring & API
- **Health Check**: `/health/` endpoint for system status
- **Statistics API**: `/api/stats/` for POI metrics
- **Search API**: `/api/search/` with filtering options
- **Django Admin**: Full-featured admin interface with search and filters
- **Logging**: Rotating logs in `logs/django.log`

## Quick Start

1. **Install and Setup**:
```bash
git clone <repository-url>
cd SearchSmartly
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
```

2. **Import Sample Data**:
```bash
python manage.py import_poi sample_data/pois.csv
```

3. **Run the Application**:
```bash
python manage.py runserver
```

4. **Access the Admin**: Visit `http://127.0.0.1:8000/admin/`

## Available Endpoints

- `GET /admin/` - Django admin interface
- `GET /health/` - Application health check
- `GET /api/stats/` - POI statistics  
- `GET /api/search/` - POI search API

## Troubleshooting

**Import Issues**:
- Check logs in `logs/django.log`
- Use `--dry-run` to validate data first
- Verify file permissions and encoding (UTF-8)