# Timelapse Workplace

A comprehensive timelapse video capture system with PostgreSQL database integration, automatic image preprocessing, and intelligent storage management.

## 🌟 Features

- **Database Integration**: PostgreSQL database with automatic fallback to RAM cache
- **Image Processing**: Automatic WebP compression for storage efficiency
- **Smart Storage Management**: 250MB database limit with intelligent frame management
- **RAM Cache Fallback**: 40-frame cache when database is unavailable
- **Chunked Backups**: Automatic local backups split into manageable chunks
- **RESTful API**: Complete web server with health monitoring
- **Safety Mechanisms**: Memory management and database size monitoring
- **Single Video Mode**: Overwrites old videos when new ones start

## 🏗️ Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   Web Server    │────│ Database Handler │────│   PostgreSQL    │
│   (FastAPI)     │    │                  │    │   Database      │
└─────────────────┘    └──────────────────┘    └─────────────────┘
         │                       │                        │
         │                       │                        │
    ┌────▼────┐              ┌───▼───┐              ┌─────▼─────┐
    │   API   │              │  RAM  │              │  Chunked  │
    │Endpoints│              │ Cache │              │  Backups  │
    └─────────┘              └───────┘              └───────────┘
```

## 🚀 Quick Start

### Prerequisites

- Python 3.8 or higher
- PostgreSQL database (optional - will use RAM cache if unavailable)
- pip (Python package manager)

### Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/cucuctt1/timelapse_wplace.git
   cd timelapse_wplace
   ```

2. **Run the setup script:**
   ```bash
   python setup.py
   ```
   
   This will:
   - Install all dependencies
   - Create necessary directories
   - Set up environment configuration
   - Run basic tests

3. **Configure your environment:**
   
   Edit `.env` file with your settings:
   ```env
   # Capture coordinates (tile_x,tile_y,crop_x,crop_y)
   CORD_START=1983,1387,792,878
   CORD_END=1984,1388,91,177
   
   # PostgreSQL Database URL
   DATABASE_URL=postgresql://username:password@host:port/database_name
   
   # Capture interval in seconds
   INTERVAL=60
   
   # Server configuration
   HOST=0.0.0.0
   PORT=8000
   ```

4. **Start the server:**
   ```bash
   python server.py
   ```

## 📖 Usage

### Web API Endpoints

The server provides a RESTful API accessible at `http://localhost:8000`

#### Core Endpoints

- **`GET /`** - API information and available endpoints
- **`GET /health`** - System health check and status
- **`GET /status`** - Detailed system status including database and cache info

#### Capture Control

- **`POST /capture/start`** - Start timelapse capture
- **`POST /capture/stop`** - Stop timelapse capture

#### Data Management

- **`GET /video/info`** - Get current video information
- **`DELETE /video/reset`** - Reset current video (start fresh)
- **`POST /backup`** - Create local backup (runs in background)

### Command Line Tools

#### Data Crawler/Backup Tool

```bash
# Create backup
python -m app.data_crawler --action backup

# List all backups
python -m app.data_crawler --action list

# Verify backup integrity
python -m app.data_crawler --action verify

# Cleanup old backups (keep 5 most recent)
python -m app.data_crawler --action cleanup --keep-backups 5
```

### Usage Examples

1. **Start capturing:**
   ```bash
   curl -X POST http://localhost:8000/capture/start
   ```

2. **Check status:**
   ```bash
   curl http://localhost:8000/status
   ```

3. **Create backup:**
   ```bash
   curl -X POST http://localhost:8000/backup
   ```

## 🔧 Configuration

### Environment Variables

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `CORD_START` | Start coordinates (tile_x,tile_y,crop_x,crop_y) | - | Yes |
| `CORD_END` | End coordinates (tile_x,tile_y,crop_x,crop_y) | - | Yes |
| `DATABASE_URL` | PostgreSQL connection string | - | No* |
| `INTERVAL` | Capture interval in seconds | 60 | No |
| `HOST` | Server host address | 0.0.0.0 | No |
| `PORT` | Server port | 8000 | No |
| `BACKUP_DIR` | Backup directory path | backups | No |

*Database is optional - system will use RAM cache if unavailable

### Database Schema

The system creates two main tables:

- **`videos`**: Stores video metadata and statistics
- **`frames`**: Stores compressed WebP frame data

## 💾 Storage Management

### Database Limits

- **Maximum database size**: 250MB
- **Automatic cleanup**: Removes 25% of oldest frames when 80% full
- **Single video storage**: New videos overwrite old ones

### RAM Cache

- **Maximum frames**: 40 frames
- **Automatic eviction**: FIFO (First In, First Out)
- **Fallback mode**: Activates when database is unavailable

### Backup System

- **Chunked zips**: Split into 50MB chunks by default
- **Metadata files**: JSON files with backup information
- **Integrity verification**: Built-in backup verification
- **Automatic cleanup**: Configurable retention policy

## 🛡️ Safety Features

1. **Database Health Monitoring**: Continuous health checks
2. **Automatic Fallback**: Seamless switch to RAM cache
3. **Memory Management**: Automatic cleanup to prevent overflow
4. **Error Handling**: Comprehensive error handling and logging
5. **Graceful Degradation**: System continues working in degraded mode

## 📊 Monitoring

### Health Check Response

```json
{
  "status": "healthy",
  "database": "connected",
  "timestamp": "2025-10-01T09:00:00",
  "cache_frames": 0
}
```

### Status Response

```json
{
  "capturing": true,
  "database_connected": true,
  "storage_mode": "database",
  "video_info": {
    "source": "database",
    "video_name": "timelapse_20251001_090000",
    "created_at": "2025-10-01T09:00:00",
    "frames_count": 150,
    "total_size_mb": 25.5
  },
  "system_limits": {
    "max_database_size_mb": 250,
    "max_cache_frames": 40,
    "current_cache_frames": 0
  }
}
```

## 🔄 Development

### Project Structure

```
timelapse_wplace/
├── app/
│   ├── database_handler.py    # Database operations and management
│   ├── snap_shot.py          # Image capture functionality
│   └── data_crawler.py       # Backup and data management
├── server.py                 # FastAPI web server
├── setup.py                  # Installation script
├── requirements.txt          # Python dependencies
├── .env                      # Environment configuration
└── README.md                # This file
```

### Adding New Features

The system is designed for easy extension:

1. **New API endpoints**: Add to `server.py`
2. **Database operations**: Extend `DatabaseHandler` class
3. **Image processing**: Modify preprocessing methods
4. **Backup formats**: Extend `DataCrawler` class

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## ⚠️ Important Notes

- **Server Limitations**: Designed for 250MB total system limit
- **PostgreSQL Setup**: Database URL must be configured for full functionality
- **Coordinate Format**: Ensure coordinates are in correct format (tile_x,tile_y,crop_x,crop_y)
- **Production Use**: Set `reload=False` in uvicorn configuration for production

## 🆘 Troubleshooting

### Common Issues

1. **Database connection failed**: Check DATABASE_URL and PostgreSQL availability
2. **Import errors**: Run `python setup.py` to install dependencies
3. **Capture coordinates error**: Verify CORD_START and CORD_END format
4. **Memory issues**: System will automatically fallback to cache mode

### Logs

The system provides comprehensive logging. Check console output for:
- Database connection status
- Frame capture success/failure
- Backup operations
- System health status

## 📞 Support

For issues and questions:
1. Check the troubleshooting section above
2. Review the logs for error messages
3. Open an issue on GitHub with detailed information
