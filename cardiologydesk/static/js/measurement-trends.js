(() => {
    const {charts, rows} = JSON.parse(document.getElementById('trend-data').textContent);
    const choice = document.getElementById('trend-choice');
    const target = document.getElementById('ldl-target');
    const targetLabel = document.getElementById('target-label');
    const canvas = document.getElementById('trend-chart');
    const styles = getComputedStyle(canvas);
    const colors = ['primary', 'success', 'danger', 'indigo'].map(
        name => styles.getPropertyValue('--bs-' + name).trim()
    );
    let chart;

    function hasData([, , fields]) {
        return rows.some(row => Object.keys(fields).some(key => row[key] !== null));
    }

    function draw() {
        chart?.destroy();
        const selected = charts[choice.selectedIndex];
        const [name, unit, fields] = selected;
        const empty = !hasData(selected);
        document.getElementById('trend-empty').hidden = !empty;
        document.getElementById('trend-plot').hidden = empty;
        targetLabel.hidden = empty || !fields.ldl_cholesterol;
        if (empty) return;

        canvas.setAttribute('aria-label', name + ' (' + unit + ')');
        const datasets = Object.entries(fields).map(([key, label], index) => ({
            label,
            data: rows.map(row => row[key]),
            borderColor: colors[index],
            backgroundColor: colors[index],
            spanGaps: false,
        }));
        if (!targetLabel.hidden && target.validity.valid && target.value !== '') {
            datasets.push({
                label: targetLabel.textContent.trim(),
                data: rows.map(() => target.valueAsNumber),
                borderColor: styles.getPropertyValue('--bs-secondary').trim(),
                borderDash: [6, 4],
                pointRadius: rows.length === 1 ? 4 : 0,
            });
        }
        chart = new Chart(canvas, {
            type: 'line',
            data: {labels: rows.map(row => row.date + ' · #' + row.sequence), datasets},
            options: {
                animation: false,
                maintainAspectRatio: false,
                borderWidth: 2,
                plugins: {
                    legend: {labels: {usePointStyle: true, pointStyle: 'circle', boxHeight: 8}},
                },
                interaction: {mode: 'index', intersect: false},
                scales: {
                    x: {ticks: {maxRotation: 0}},
                    y: {title: {display: true, text: unit}},
                },
            },
        });
    }

    choice.selectedIndex = Math.max(0, charts.findIndex(hasData));
    choice.addEventListener('change', draw);
    target.addEventListener('input', draw);
    draw();
})();
