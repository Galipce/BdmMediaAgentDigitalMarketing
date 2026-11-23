import React from "react";

export const metadata = {
  title: "BDM Media — AI Digital Marketing Platform",
  description: "Creator x Brand collaboration, story engine, and AI video editor"
};

export default function RootLayout({
  children
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="tr">
      <head>
        <style
          dangerouslySetInnerHTML={{
            __html: ":focus-visible { outline: 3px solid #A5B4FC; outline-offset: 2px; }",
          }}
        />
      </head>
      <body
        style={{
          margin: 0,
          fontFamily:
            "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
          backgroundColor: "#0B0F19",
          color: "#F3F4F6",
          minHeight: "100vh"
        }}
      >
        {children}
      </body>
    </html>
  );
}
