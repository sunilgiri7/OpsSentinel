FROM node:22-bookworm-slim
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY docs/api/workspaces.json /app/docs/api/workspaces.json
COPY frontend/ ./
ENV BACKEND_ORIGIN=http://backend:8000
RUN npm run build
CMD ["npm", "run", "start", "--", "--hostname", "0.0.0.0"]
