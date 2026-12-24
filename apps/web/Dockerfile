FROM node:26-trixie-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY . .
# The browser calls this address, and Next.js writes it into the files at build time.
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
# The API types are committed, so the build does not need the API's schema file.
RUN BUILD_STANDALONE=1 NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL npx next build

FROM node:26-trixie-slim
WORKDIR /app
ENV NODE_ENV=production HOSTNAME=0.0.0.0
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
