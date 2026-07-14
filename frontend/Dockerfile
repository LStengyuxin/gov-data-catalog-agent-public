# 前端镜像：多阶段构建 —— 第一阶段编译，第二阶段只留产物 + Nginx
# ---------------------------------------------------------------

# 阶段1（build）：用 Node 环境把 Vue 源码编译成静态文件
FROM node:20-slim AS build
WORKDIR /app
# 先复制依赖清单装依赖（同样是缓存优化）
COPY frontend/package*.json ./
RUN npm install
# 复制前端源码并构建，产物在 /app/dist
COPY frontend ./
RUN npm run build

# 阶段2（运行）：只用一个轻量 Nginx，把上一阶段的 dist 拷进来托管
# —— 最终镜像里没有 node_modules、没有源码，只有编译好的静态文件，体积极小
FROM nginx:alpine
# 把构建产物放到 Nginx 的网站根目录
COPY --from=build /app/dist /usr/share/nginx/html
# 用我们自己的 Nginx 配置（反向代理 + SSE 不缓冲）
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
