# PDF working guide in production

Open Documentation → PDF Working Guide to read the embedded PDF or download it. The same viewer is available from the guide cards in the documentation.

The source asset is `frontend/public/docs/FAIQMS-Working-Guide.pdf`. Vite copies it into `dist/docs/`, and the frontend Docker image copies the complete dist directory into nginx. The Docker build fails if the PDF is missing or empty. No host file, runtime PDF generation, database row or separate volume is required. Container restarts and recreation from the same image retain the guide.

Deploy updated documentation with `docker compose up -d --build frontend`. For a registry deployment, build and push the updated frontend image and roll out that image. Do not mount an empty directory over `/usr/share/nginx/html` or its docs subdirectory, as that would hide the bundled files. Nginx serves documentation assets directly and returns 404 for missing documents rather than the application HTML.

To regenerate the guide after editing its source content, run `python docs/build_working_guide.py` with ReportLab installed, review the generated PDF, and rebuild the frontend image. Include `frontend/public/docs/` in the production build context.

The in-app reader displays bundled page images to work even in browsers without an embedded PDF plugin. Regenerate these after changing the PDF using `pdftoppm -jpeg -r 105 -jpegopt quality=85 frontend/public/docs/FAIQMS-Working-Guide.pdf frontend/public/docs/working-guide/page`. Keep the page count in WorkflowStatusDocumentation.tsx aligned with the generated guide.
