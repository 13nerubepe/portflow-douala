# Étape 1 : construire l'application Angular
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npx ng build --configuration production

# Étape 2 : servir les fichiers construits avec nginx (image légère)
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/portflow-dashboard/browser /usr/share/nginx/html
EXPOSE 80
