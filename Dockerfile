
FROM python:3.12

WORKDIR /app

# Copy only requirements first (better Docker caching)
COPY backend/requirements.txt backend/requirements.txt

# Install Python dependencies
RUN pip install --no-cache-dir -r backend/requirements.txt

# Copy the complete AskNexa project
COPY . .

# Make the startup script executable
RUN chmod +x scripts/start_dev.sh

# Tell Docker this directory contains persistent data
VOLUME ["/app/data"]

# Backend listens on port 8080
EXPOSE 8080

# Start the application
CMD ["bash", "./scripts/start_dev.sh"]