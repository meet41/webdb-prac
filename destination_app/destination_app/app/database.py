from motor.motor_asyncio import AsyncIOMotorClient

MONGO_URI = "mongodb://localhost:27017"
client = AsyncIOMotorClient(MONGO_URI)
db = client["destination_db"]

webhooks_collection = db["received_webhooks"]
config_collection = db["config"]