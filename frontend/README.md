# Frontend development

The app uses the supplied v0 React and TypeScript components and compiles them to local assets with Next.js. The files in out are included in both releases and loaded directly by WebView2.

Use Node.js 24 and pnpm 11.25 or a compatible later version. In this directory, install the pinned packages and rebuild.

~~~powershell
pnpm --config.manage-package-manager-versions=false install --frozen-lockfile
$env:NEXT_TELEMETRY_DISABLED = '1'
node node_modules/next/dist/bin/next build
~~~

For type checking in an editor or command line, use TypeScript from the installed dependencies. The production build also checks types. To see data from the hardware backend, run launch.bat from the project root. Add --demo to preview the native interface with sample controller readings.

The frontend uses the five explicit functions defined in lib/desktop.ts. The desktop host reads the compiled files from out. Bootstrap renders the searching state until the host delivers a snapshot. All mock controller data comes from the explicit Python demo backend.
