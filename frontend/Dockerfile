
# Stage 1: Build the React application
FROM node:22-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./

RUN npm ci

COPY . .

# Browser requests go through Nginx to FastAPI
ARG VITE_API_URL=/api
ENV VITE_API_URL=${VITE_API_URL}

RUN npm run build


# Stage 2: Serve React using Nginx
FROM nginx:stable-alpine

COPY --from=build \
    /app/dist/ \
    /usr/share/nginx/html/

COPY nginx/default.conf \
    /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
