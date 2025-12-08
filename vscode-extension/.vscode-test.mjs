import { defineConfig } from '@vscode/test-cli';

export default defineConfig({
    files: 'out/test/**/*.test.js',
    version: '1.85.0',
    mocha: {
        ui: 'tdd',
        color: true,
        timeout: 60000
    }
});
