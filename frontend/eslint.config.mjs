import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";

export default [
  { ignores: ["node_modules/**", ".next*/**", "public/**", "next-env.d.ts"] },
  {
    files: [
      "app/**/*.{ts,tsx}",
      "components/**/*.{ts,tsx}",
      "hooks/**/*.{ts,tsx}",
      "lib/**/*.{ts,tsx}",
    ],
    languageOptions: {
      parser: tseslint.parser,
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    plugins: { "react-hooks": reactHooks },
    rules: {
      "no-debugger": "error",
      "no-constant-condition": ["error", { checkLoops: false }],
      "no-dupe-else-if": "error",
      "no-unreachable": "error",
      "no-unsafe-finally": "error",
      "react-hooks/rules-of-hooks": "error",
    },
  },
  {
    files: [
      "components/home/**/*.tsx",
      "hooks/use-home-weather.ts",
      "hooks/use-chat-generation.ts",
      "hooks/use-chat-request-flow.ts",
    ],
    rules: { "react-hooks/exhaustive-deps": "error" },
  },
];
