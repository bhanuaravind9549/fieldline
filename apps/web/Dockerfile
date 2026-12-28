FROM node:22-alpine
WORKDIR /app
COPY package.json .
RUN npm install
COPY . .
ARG FIELDLINE_API_URL=http://api:8000
ENV FIELDLINE_API_URL=$FIELDLINE_API_URL
RUN npm run build
EXPOSE 3000
CMD ["npm", "start"]
