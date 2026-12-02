export default {
  async rewrites() {
    return [{source: "/api/v1/:path*", destination: `${process.env.BACKEND_ORIGIN ?? "http://127.0.0.1:8000"}/api/v1/:path*`}];
  },
};
