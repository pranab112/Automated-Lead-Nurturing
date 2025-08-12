# Automated Lead Nurturing System

A comprehensive marketing automation platform that integrates HubSpot, Mailchimp, and Twilio to create sophisticated lead nurturing workflows with advanced chaining, conditional logic, and failure isolation.

## 🚀 Features

### Core Functionality
- **Multi-Platform Integration**: HubSpot (CRM), Mailchimp (Email), Twilio (SMS)
- **Advanced Workflow Engine**: Chain multiple actions with conditional branching
- **Intelligent Lead Scoring**: Configurable scoring rules with automatic lifecycle progression
- **Retry Logic & Failure Isolation**: Robust error handling with exponential backoff
- **Real-time Analytics**: Comprehensive performance monitoring and reporting

### Workflow Capabilities
- **Connected Actions**: Link multiple marketing actions in sequence
- **Conditional Logic**: Branch workflows based on lead properties and behavior
- **Data Flow**: Pass data between workflow steps for personalization
- **Event Triggers**: Respond to lead actions, score changes, lifecycle updates
- **Background Processing**: Asynchronous execution with ARQ task queue

### Integrations
- **HubSpot**: Contact management, deal creation, activity logging
- **Mailchimp**: Email campaigns, list management, automation sequences
- **Twilio**: SMS messaging, phone validation, multi-channel communication

## 🏗️ Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   FastAPI       │    │   Workflow      │    │   Integration   │
│   REST API      │────│   Engine        │────│   Layer         │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         │                       │                       │
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   PostgreSQL    │    │   Redis         │    │   External      │
│   Database      │    │   Task Queue    │    │   APIs          │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 🛠️ Setup

### Prerequisites
- Python 3.8+
- PostgreSQL
- Redis
- API keys for HubSpot, Mailchimp, and Twilio

### Installation

1. **Clone the repository**
```bash
git clone <repository-url>
cd automated-lead-nurturing
```

2. **Install dependencies**
```bash
pip install -r requirements.txt
```

3. **Environment Configuration**
```bash
cp .env.example .env
# Edit .env with your configuration
```

Required environment variables:
```env
# Database
DATABASE_URL=postgresql://user:password@localhost:5432/lead_nurturing

# Redis
REDIS_URL=redis://localhost:6379/0

# HubSpot
HUBSPOT_API_KEY=your_hubspot_api_key
HUBSPOT_BASE_URL=https://api.hubapi.com

# Mailchimp
MAILCHIMP_API_KEY=your_mailchimp_api_key
MAILCHIMP_SERVER_PREFIX=us1

# Twilio
TWILIO_ACCOUNT_SID=your_twilio_account_sid
TWILIO_AUTH_TOKEN=your_twilio_auth_token
TWILIO_PHONE_NUMBER=+1234567890

# Application
SECRET_KEY=your_secret_key
DEBUG=True
```

4. **Database Setup**
```bash
# The application will create tables automatically on startup
python examples/setup_sample_data.py
```

5. **Start the Application**
```bash
# Start the API server
python main.py

# In another terminal, start the background worker
python -m app.workers.workflow_worker
```

## 📚 API Documentation

The API documentation is available at `http://localhost:8000/docs` when the server is running.

### Key Endpoints

#### Leads
- `GET /api/v1/leads/` - List leads with filtering
- `POST /api/v1/leads/` - Create a new lead
- `PUT /api/v1/leads/{id}` - Update lead information
- `POST /api/v1/leads/bulk-import` - Import multiple leads
- `POST /api/v1/leads/{id}/score` - Trigger lead scoring

#### Workflows
- `GET /api/v1/workflows/` - List workflows
- `POST /api/v1/workflows/` - Create workflow
- `POST /api/v1/workflows/trigger` - Manually trigger workflows
- `GET /api/v1/workflows/{id}/executions` - View executions

#### Analytics
- `GET /api/v1/analytics/dashboard` - Dashboard metrics
- `GET /api/v1/analytics/workflows` - Workflow performance
- `GET /api/v1/analytics/leads` - Lead analytics

## 🔄 Workflow Examples

### Welcome Email Sequence
```json
{
  "name": "Welcome Email Sequence",
  "trigger_type": "lead_created",
  "steps": [
    {
      "action_type": "add_to_mailchimp_list",
      "config": {
        "list_id": "welcome_sequence",
        "tags": ["new_lead"]
      }
    },
    {
      "action_type": "send_email",
      "config": {
        "template": "welcome_email",
        "subject": "Welcome {first_name}!"
      }
    },
    {
      "action_type": "wait",
      "config": {
        "duration": 86400
      }
    },
    {
      "action_type": "update_score",
      "config": {
        "action": "add",
        "value": 10
      }
    }
  ]
}
```

### Conditional Lead Scoring
```json
{
  "name": "Lead Scoring Workflow",
  "trigger_type": "score_changed",
  "trigger_config": {
    "min_score": 80
  },
  "steps": [
    {
      "action_type": "update_lifecycle_stage",
      "config": {
        "stage": "marketing_qualified_lead"
      }
    },
    {
      "action_type": "create_deal",
      "config": {
        "deal_properties": {
          "dealname": "{first_name} {last_name} - {company}",
          "amount": "10000"
        }
      }
    },
    {
      "action_type": "send_sms",
      "config": {
        "message": "A sales rep will contact you soon!"
      },
      "condition": "lead.phone is not None"
    }
  ]
}
```

## 🎯 Lead Scoring

The system includes a flexible lead scoring engine with configurable rules:

### Default Scoring Rules
- **Business Email Domain**: +10 points
- **Decision Maker Title**: +15 points  
- **Complete Profile**: +20 points
- **Enterprise Company**: +15 points
- **Recent Activity**: +10 points
- **High Intent Tags**: +25 points

### Custom Rules
Create custom scoring rules with Python expressions:

```python
{
  "name": "High Value Industry",
  "condition": "custom_properties.get('industry') in ['Technology', 'Healthcare']",
  "points": 15,
  "description": "Technology or Healthcare industry"
}
```

## 🔧 Action Types

### Communication Actions
- `send_email` - Send email via Mailchimp
- `send_sms` - Send SMS via Twilio

### Data Actions  
- `update_score` - Modify lead score
- `add_tag` / `remove_tag` - Manage lead tags
- `update_lifecycle_stage` - Change lifecycle stage

### Integration Actions
- `update_hubspot` - Sync data to HubSpot
- `create_deal` - Create sales opportunity
- `add_to_mailchimp_list` - Add to email list

### Control Actions
- `wait` - Delay execution
- `condition` - Conditional branching
- `webhook` - Call external API

## 📊 Analytics & Monitoring

### Dashboard Metrics
- Total leads and conversion rates
- Active workflows and execution success rates
- Campaign performance across platforms
- Lead score distribution and lifecycle progression

### Workflow Analytics
- Execution success/failure rates
- Average execution duration
- Step-by-step performance analysis
- Daily execution trends

### Lead Analytics
- Lead creation trends
- Score distribution analysis  
- Source performance breakdown
- Activity level segmentation

## 🚨 Error Handling & Reliability

### Retry Logic
- Exponential backoff for transient failures
- Configurable retry attempts per workflow
- Dead letter queue for permanent failures

### Failure Isolation
- Individual step failures don't stop entire workflow
- Detailed error logging and tracking
- Manual retry capabilities via API

### Monitoring
- Comprehensive logging with structured data
- Performance metrics collection
- Real-time execution status tracking

## 🧪 Testing

Run the sample data setup to test the system:

```bash
python examples/setup_sample_data.py
```

This creates:
- Sample leads with various properties
- Pre-configured workflows
- Test campaigns and activities
- Scoring rule examples

## 🔐 Security

- API key authentication for external services
- Input validation and sanitization
- SQL injection protection
- Rate limiting on API endpoints

## 🚀 Deployment

### Docker Deployment
```bash
# Build the application
docker build -t lead-nurturing .

# Run with docker-compose
docker-compose up -d
```

### Production Configuration
- Use environment variables for secrets
- Configure SSL/TLS for external API calls
- Set up monitoring and alerting
- Enable database connection pooling
- Configure Redis persistence

## 📈 Performance

### Scalability Features
- Asynchronous processing with ARQ
- Database connection pooling
- Horizontal scaling support
- Caching for frequently accessed data

### Optimization
- Indexed database queries
- Batch processing for bulk operations
- Connection pooling for external APIs
- Background task queuing

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License.

## 🆘 Support

For questions and support:
- Check the API documentation at `/docs`
- Review the example workflows in `/examples`
- Check the logs for error details
- Open an issue for bug reports

---

**Built with FastAPI, SQLAlchemy, ARQ, and integrations for HubSpot, Mailchimp, and Twilio.**