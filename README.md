# webhook-management-A
# Webhook Management Platform
- This project to design and build a Webhook Management Platform inspired by Hookdeck (hookdeck.com).

## Features
- **Multi-Tenant Architecture**
- **User Authentication**: Register and Login with JWT based Authentication
- **Organization Management**: Organization Creation and Join Existing Organization with `Org-Code` with RBAC functionality.
- **Project Management**: It include Project Creation, Updation, Delete (CRUD) operation with RBAC functionality.
- **Source Management**: A representation of a third-party service that sends HTTP requests to our gateway. Each Source has a unique ingestion URL. Optionally protected by HMAC, Basic Auth, or API Key verification.
- **Destination Management**: Any endpoint where events should be delivered. POC will support HTTP destinations and a CLI destination.
- **Connection Management**: A directed link from one Source to one Destination. Holds the routing Rules. A single Source can fan out to many Destinations via multiple Connections.
- **Profile Management**: User Profile Mangement Page where user can see its Own Profile Details, associated Organization name with its Role, can Change Password.
- **Dashboard**: This is where user can see its Organization Name, Total Projects Created, Active Projects, Organization-Join Code, can create & show list of Projects in its Organization.
- **Setting**: This is where User can Control Organization Project Access to its members which includes General Organization Profile details, Members Page where can manage projects members, allow members access to respective Projects with Join Request Page and Delete Organization Control available only to `Owner` only.

## Technology Stack

### Frontend
- **Jinja Template**

### Backend:
- **Python**
- **FastAPI**
- **Redis**
- **Celery**

### Database
- **MySQL**
- **MongoDB**

## Installation
### Prerequisites
- Install Python, MySQL, MongoDB, Redis

### Project Setup Steps
### => Live Project [URL](https://beeriest-ulteriorly-elijah.ngrok-free.dev/)
1. Clone the repository:
   ```bash
   git clone https://github.com/ketulsimp/webhook-management-A.git
   ```
2. Install Backend Dependency:
   ```bash
   pip install -r requirements.txt
   ```
3. Start Frontend:
   ```bash
   uvicorn app.main:app --reload
   ```
4. Setup `.env` file in your system and configure it
5. Start Celery Worker:
    ```bash
    a) uvicorn app.main:app --reload --workers 4
    b) celery -A app.celery_app worker -Q delivery_0,delivery_1,delivery_2,delivery_3 --loglevel=info --concurrency=16
    c) celery -A app.celery_app worker  -Q ingest --loglevel=info --concurrency=4
    ```

## Project Members
- **Meet Patel**
- **Jainam Shah**
- **Shwetarani Patel**
- **Bhavin Mokariya**
