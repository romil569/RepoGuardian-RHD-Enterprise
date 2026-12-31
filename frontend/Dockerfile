FROM node:22-alpine AS deps
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY frontend/ ./
# The browser calls this address, so it is fixed when the image is built.
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app/package.json /app/next.mjs ./
COPY --from=build /app/.next ./.next
COPY --from=build /app/node_modules ./node_modules
USER node
EXPOSE 3000
# Inside a container, the published port decides who can reach it.
CMD ["npm", "run", "start", "--", "--hostname", "0.0.0.0"]
