// ── MAP ───────────────────────────────────────────────────────────────────
        let map = L.map('map').setView([-5.03707, -80.65447], 11);

        map.pm.setLang('es');

        var sateliteBase = 'https://mt{s}.google.com/vt/lyrs=s&x={x}&y={y}&z={z}';
        L.tileLayer(sateliteBase, {
            subdomains: ['0', '1', '2', '3'],
            maxZoom: 20,
            attribution: '&copy; Google Maps'
        }).addTo(map);

        L.control.locate({
            strings: {
                title: "Centrar el mapa en mi ubicación",
            }
        }).addTo(map);

        // ── STATE ─────────────────────────────────────────────────────────────────
        let currentPolygon = null;
        let polygonCoords = null;
        let sessionId = null;
        let overlays = { ndvi: null, ndwi: null, rgb: null, seg: null };
        let activeOverlay = 'ndvi';
        let mapBounds = null;
        let setup = null;
        let area = null;

        map.pm.addControls({
            position: 'topleft',
            drawMarker: false,
            drawCircleMarker: false,
            drawPolyline: false,
            drawCircle: false,
            drawText: false,
            rotateMode: false,
            dragMode: false,
            cutPolygon: false,
            removalMode: false,
            editMode: false,
        });

        // ── DEFAULT DATES (fecha local, no UTC) ───────────────────────────────────
        const toLocalISODate = (date) => {
            const year = date.getFullYear();
            const month = String(date.getMonth() + 1).padStart(2, '0');
            const day = String(date.getDate()).padStart(2, '0');
            return `${year}-${month}-${day}`;
        };

        const today = new Date();
        const d30 = new Date(today);
        d30.setDate(d30.getDate() - 30);

        const startDateInput = document.getElementById('start-date');
        const endDateInput = document.getElementById('end-date');
        const todayISO = toLocalISODate(today);

        endDateInput.value = todayISO;
        endDateInput.max = todayISO;
        startDateInput.value = toLocalISODate(d30);
        startDateInput.max = todayISO;
        endDateInput.min = startDateInput.value;
        startDateInput.addEventListener('change', () => {
            endDateInput.min = startDateInput.value;
        });

        // ── SETUP ─────────────────────────────────────────────────────────────────
        const envVars = async () => {
            try {
                const healthCheck = await fetch('/api/v1/health');
                if (!healthCheck.ok) throw new Error(`HTTP ${healthCheck.status}`);
                setup = await healthCheck.json();
                if (!setup.sentinel_hub_configured) {
                    setStatus('Sentinel Hub no está configurado. Revisa el archivo .env.', 'err');
                }
            } catch (error) {
                setup = null;
                setStatus(`No se pudo verificar el servicio: ${error.message}`, 'err');
            } finally {
                if (currentPolygon) updatePolyStatus();
                checkRunnable();
            }
        };
        envVars();

        // ── DRAW EVENTS ───────────────────────────────────────────────────────────
        map.on('pm:create', e => {
            e.layer.setStyle({fillOpacity: 0.0});

            if (currentPolygon) {
                document.getElementById('btn-edit').textContent = "✎ Editar polígono";
                map.removeLayer(currentPolygon);
            }

            currentPolygon = e.layer;
            polygonCoords = currentPolygon.getLatLngs()[0];
            updatePolyStatus();
            checkRunnable();
            setStatus('Polígono creado.', 'ok');

            document.getElementById('btn-edit').disabled = false;
            document.getElementById('btn-clear').disabled = false;

            currentPolygon.on('pm:edit', () => {
                polygonCoords = currentPolygon.getLatLngs()[0];
                updatePolyStatus();
                checkRunnable();
            });

            currentPolygon.on('pm:remove', () => {
                currentPolygon = null;
                updatePolyStatus();
                checkRunnable();
            });
        });

        // ── TABS ──────────────────────────────────────────────────────────────────
        const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
        const tabPanels = new Map(
            tabs.map(tab => [tab.dataset.tab, document.getElementById('tab-' + tab.dataset.tab)])
        );

        function selectTab(tab, moveFocus = false) {
            tabs.forEach(t => {
                const selected = t === tab;
                t.setAttribute('aria-selected', String(selected));
                t.tabIndex = selected ? 0 : -1;
                tabPanels.get(t.dataset.tab).hidden = !selected;
            });
            if (moveFocus) tab.focus();
        }

        tabs.forEach(tab => {
            tab.addEventListener('click', () => selectTab(tab));

            tab.addEventListener('keydown', event => {
                const index = tabs.indexOf(tab);
                let next = null;

                switch (event.key) {
                    case 'ArrowRight':
                        next = tabs[(index + 1) % tabs.length];
                        break;
                    case 'ArrowLeft':
                        next = tabs[(index - 1 + tabs.length) % tabs.length];
                        break;
                    case 'Home':
                        next = tabs[0];
                        break;
                    case 'End':
                        next = tabs[tabs.length - 1];
                        break;
                    default:
                        return;
                }

                event.preventDefault();
                selectTab(next, true);
            });
        });

        // ── DRAWER MÓVIL ──────────────────────────────────────────────────────────
        const mobileQuery = window.matchMedia('(max-width: 820px)');
        const sidebarEl = document.getElementById('sidebar');
        const sidebarToggle = document.getElementById('sidebar-toggle');
        const sidebarBackdrop = document.getElementById('sidebar-backdrop');
        let sidebarOpen = false;

        function setSidebarOpen(open) {
            sidebarOpen = Boolean(open) && mobileQuery.matches;
            document.body.classList.toggle('sidebar-open', sidebarOpen);
            sidebarToggle.setAttribute('aria-expanded', String(sidebarOpen));
            sidebarToggle.setAttribute(
                'aria-label',
                sidebarOpen ? 'Cerrar panel de controles' : 'Abrir panel de controles'
            );
            sidebarToggle.textContent = sidebarOpen ? '✕' : '☰';
            sidebarBackdrop.hidden = !sidebarOpen;
            sidebarEl.inert = mobileQuery.matches && !sidebarOpen;

            if (sidebarOpen) {
                const selectedTab = sidebarEl.querySelector('[role="tab"][aria-selected="true"]');
                if (selectedTab) selectedTab.focus();
            }
        }

        sidebarToggle.addEventListener('click', () => setSidebarOpen(!sidebarOpen));
        sidebarBackdrop.addEventListener('click', () => {
            setSidebarOpen(false);
            sidebarToggle.focus();
        });
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && sidebarOpen) {
                setSidebarOpen(false);
                sidebarToggle.focus();
            }
        });

        const closeSidebarOnViewportChange = () => setSidebarOpen(false);
        if (typeof mobileQuery.addEventListener === 'function') {
            mobileQuery.addEventListener('change', closeSidebarOnViewportChange);
        } else {
            mobileQuery.addListener(closeSidebarOnViewportChange);
        }
        setSidebarOpen(false);

        // ── CLOUD SLIDER ──────────────────────────────────────────────────────────
        document.getElementById('cloud-slider').addEventListener('input', e => {
            document.getElementById('cloud-val').textContent = e.target.value + '%';
        });

        // ── THRESHOLD SLIDERS ─────────────────────────────────────────────────────
        document.getElementById('ndwi-th').addEventListener('input', e => {
            document.getElementById('ndwi-th-val').textContent = (parseInt(e.target.value, 10) / 100).toFixed(2);
        });
        document.getElementById('ndvi-th').addEventListener('input', e => {
            document.getElementById('ndvi-th-val').textContent = (parseInt(e.target.value, 10) / 100).toFixed(2);
        });

        // ── SEGMENTATION VISIBILITY SWITCH ────────────────────────────────────────
        document.getElementById('seg-visible').addEventListener('change', e => {
            toggleSegOverlay(e.currentTarget.checked);
        });

        // ── UI HELPERS ────────────────────────────────────────────────────────────
        function getCoords() {
            if (!currentPolygon) return [];
            const latlngs = currentPolygon.getLatLngs()[0];
            return latlngs.map(ll => ({ lng: ll.lng, lat: ll.lat }));
        }

        function updatePolyStatus() {
            const el = document.getElementById('poly-status');
            if (!currentPolygon) {
                area = null;
                el.textContent = 'Sin polígono dibujado…';
                el.classList.remove('has-poly', 'has-invalid-poly');
                return;
            }

            const areaKm2 = turf.area(currentPolygon.toGeoJSON()) / 1_000_000;
            area = areaKm2.toFixed(2);
            const maxAreaKm2 = setup?.max_area_km2;

            if (maxAreaKm2 == null) {
                el.classList.remove('has-poly');
                el.textContent = `⚠ ${area} km² · no se pudo validar el área (servicio no disponible)`;
                el.classList.add('has-invalid-poly');
            } else if (areaKm2 <= maxAreaKm2) {
                el.classList.remove('has-invalid-poly');
                el.textContent = `✓ ${area} km² · polígono listo`;
                el.classList.add('has-poly');
            } else {
                el.classList.remove('has-poly');
                el.textContent = `✗ ${area} km² · El polígono excede el área máxima permitida`;
                el.classList.add('has-invalid-poly');
            }
        }

        function checkRunnable() {
            const hasValidArea = document.getElementById('poly-status').classList.contains('has-poly');
            const canRun = Boolean(currentPolygon) && hasValidArea
                && setup !== null && Boolean(setup?.sentinel_hub_configured);
            document.getElementById('btn-run').disabled = !canRun;
        }

        function setStatus(msg, type = '') {
            const bar = document.getElementById('status-bar');
            bar.replaceChildren();
            if (type === 'loading') {
                const progress = document.createElement('progress');
                progress.className = 'loading-spinner';
                progress.setAttribute('aria-label', 'Procesando');
                bar.appendChild(progress);
            }
            const sp = document.createElement('span');
            sp.textContent = msg;
            sp.className = type === 'ok' ? 's-ok' : type === 'err' ? 's-err' : type === 'warn' ? 's-warn' : '';
            bar.appendChild(sp);
        }

        function fmt(v) { return typeof v === 'number' ? v.toFixed(3) : '—'; }

        // ── EDIT BUTTON ───────────────────────────────────────────────────────────
        document.getElementById('btn-edit').addEventListener('click', event => {
            const button = event.currentTarget;
            if (!currentPolygon) {
                button.disabled = true;
                return;
            }

            map.pm.toggleGlobalEditMode();
            button.textContent = map.pm.globalEditEnabled()
                ? "🖫 Guardar Cambios"
                : "✎ Editar polígono";
        });

        // ── CLEAR BUTTON ──────────────────────────────────────────────────────────
        document.getElementById('btn-clear').addEventListener('click', event => {
            if (!currentPolygon) {
                event.currentTarget.disabled = true;
                return;
            }
            if (map.pm.globalEditEnabled()) {
                map.pm.toggleGlobalEditMode();
                document.getElementById('btn-edit').textContent = "✎ Editar polígono";
            }
            map.removeLayer(currentPolygon);
            currentPolygon = null;
            sessionId = null;
            mapBounds = null;
            document.getElementById('btn-edit').textContent = "✎ Editar polígono";
            Object.keys(overlays).forEach(k => {
                if (overlays[k]) { map.removeLayer(overlays[k]); overlays[k] = null; }
            });
            document.getElementById('results-panel').classList.add('hidden');
            document.getElementById('seg-results').classList.add('hidden');
            document.getElementById('btn-seg').disabled = true;
            document.getElementById('seg-hint').classList.remove('hidden');
            updatePolyStatus(); checkRunnable();
            setStatus('Limpiado.', 'warn');
        });

        // ── OVERLAY TOGGLE ────────────────────────────────────────────────────────
        ['ndvi', 'ndwi', 'rgb'].forEach(k => {
            document.getElementById('ov-' + k).addEventListener('click', () => showOverlay(k));
        });

        function showOverlay(which) {
            activeOverlay = which;

            ['ndvi', 'ndwi', 'rgb'].forEach(k => {
                document.getElementById('ov-' + k).setAttribute('aria-pressed', String(k === which));
                if (overlays[k]) overlays[k].setOpacity(k === which ? 0.78 : 0);
            });

            // Show/hide stats panels
            document.querySelectorAll('.stats-section').forEach(s => s.classList.remove('visible'));
            document.getElementById('stats-' + which).classList.add('visible');
        }

        // ── FETCH HELPERS ─────────────────────────────────────────────────────────
        async function fetchJson(url, options) {
            const response = await fetch(url, options);
            const contentType = response.headers.get('content-type') || '';
            if (!contentType.includes('application/json')) {
                const text = (await response.text()).trim();
                throw new Error(text || `HTTP ${response.status}`);
            }
            const data = await response.json();
            if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
            return data;
        }

        // ── RUN ANALYSIS ──────────────────────────────────────────────────────────
        document.getElementById('analysis-form').addEventListener('submit', async event => {
            event.preventDefault();
            if (!currentPolygon) return;

            const formData = new FormData(event.currentTarget);
            const startDate = String(formData.get('start-date') || '');
            const endDate = String(formData.get('end-date') || '');
            if (startDate && endDate && startDate > endDate) {
                setStatus('La fecha de inicio no puede ser posterior a la fecha de fin.', 'err');
                return;
            }

            const payload = {
                polygon: { coordinates: getCoords() },
                start_date: startDate,
                end_date: endDate,
                max_cloud_coverage: Number(formData.get('cloud-coverage')),
                resolution: Number(formData.get('resolution')),
            };

            document.getElementById('btn-run').disabled = true;
            document.getElementById('results-panel').classList.add('hidden');
            setStatus('Buscando escenas Sentinel-2…', 'loading');

            try {
                const data = await fetchJson('/api/v1/ndvi', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload),
                });
                displayResults(data);
                setStatus(`· Procesamiento Multiespectral Completado ·`, 'ok');
            } catch (e) {
                setStatus(`Error: ${e.message}`, 'err');
            } finally {
                checkRunnable();
            }
        });

        // ── DISPLAY RESULTS ───────────────────────────────────────────────────────
        function displayResults(data) {
            sessionId = data.session_id;

            // NDVI
            const ns = data.ndvi_stats
            document.getElementById('ndvi-min').textContent = fmt(ns.minimum);
            document.getElementById('ndvi-max').textContent = fmt(ns.maximum);
            document.getElementById('ndvi-mean').textContent = `${fmt(ns.mean)} ± ${fmt(ns.std)}`;

            // NDWI
            const ws = data.ndwi_stats
            document.getElementById('ndwi-min').textContent = fmt(ws.minimum);
            document.getElementById('ndwi-max').textContent = fmt(ws.maximum);
            document.getElementById('ndwi-mean').textContent = `${fmt(ws.mean)} ± ${fmt(ws.std)}`;

            // RGB
            document.getElementById('scene-date').textContent = `Fecha: ${data.scene.acquisition_date}`
            const rg = data.rgb_stats;
            document.getElementById('rgb-area').textContent = `${area} km²`;
            document.getElementById('rgb-cloud').textContent = `${rg.cloud_pct.toFixed(1)} %`;

            // Map overlays
            const geom = data.polygon_geojson.geometry;
            const lats = geom.coordinates[0].map(c => c[1]);
            const lngs = geom.coordinates[0].map(c => c[0]);
            mapBounds = [[Math.min(...lats), Math.min(...lngs)], [Math.max(...lats), Math.max(...lngs)]];

            ['ndvi', 'ndwi', 'rgb'].forEach(k => {
                if (overlays[k]) map.removeLayer(overlays[k]);
                const url = data[k + '_image_url'];
                overlays[k] = L.imageOverlay(url, mapBounds, { opacity: 0 }).addTo(map);
            });

            // Show NDVI by default
            showOverlay('ndvi');
            map.fitBounds(mapBounds, { padding: [40, 40] });
            document.getElementById('results-panel').classList.remove('hidden');

            // Enable segmentation
            document.getElementById('btn-seg').disabled = false;
            document.getElementById('seg-hint').classList.add('hidden');
        }

        // ── SEGMENTATION ──────────────────────────────────────────────────────────
        document.getElementById('btn-seg').addEventListener('click', async () => {
            if (!sessionId) { setStatus('Ejecuta primero el análisis.', 'warn'); return; }

            const ndwiTh = parseInt(document.getElementById('ndwi-th').value, 10) / 100;
            const ndviTh = parseInt(document.getElementById('ndvi-th').value, 10) / 100;

            const payload = {
                session_id: sessionId,
                ndwi_threshold: ndwiTh,
                ndvi_threshold: ndviTh,
            };

            document.getElementById('btn-seg').disabled = true;
            setStatus('Segmentando…', 'loading');

            try {
                const data = await fetchJson('/api/v1/segment', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload),
                });
                displaySegmentation(data);
                setStatus('Segmentación completada.', 'ok');
            } catch (e) {
                setStatus(`Error segmentación: ${e.message}`, 'err');
            } finally {
                document.getElementById('btn-seg').disabled = !sessionId;
            }
        });

        function displaySegmentation(data) {
            const s = data.stats;
            document.getElementById('seg-water-km2').textContent = s.water_area_km2.toFixed(3);
            document.getElementById('seg-water-pct').textContent = s.water_pct.toFixed(1) + '%';
            document.getElementById('seg-forest-km2').textContent = s.forest_area_km2.toFixed(3);
            document.getElementById('seg-forest-pct').textContent = s.forest_pct.toFixed(1) + '%';
            document.getElementById('seg-results').classList.remove('hidden');

            // Actualizar overlay: eliminar el anterior, forzar cache-bust con timestamp
            if (mapBounds) {
                if (overlays.seg) { map.removeLayer(overlays.seg); overlays.seg = null; }
                const url = `${data.segmentation_image_url}?t=${Date.now()}`;
                overlays.seg = L.imageOverlay(url, mapBounds, { opacity: 0.8 }).addTo(map);
            }

            // Restablecer switch a visible para cada nuevo resultado
            const sw = document.getElementById('seg-visible');
            sw.checked = true;
        }

        function toggleSegOverlay(visible) {
            if (overlays.seg) overlays.seg.setOpacity(visible ? 0.8 : 0);
        }
