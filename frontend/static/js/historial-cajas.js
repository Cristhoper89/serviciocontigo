const CAJAS_HISTORY_API_URL = window.CabanaRoutes.apiBaseUrl;

let cajaHistory = [];
let cajaMovements = [];
let cajaExpenses = [];
let isCajaAdmin = false;
let cajaRecalcularId = null;

function historyMoney(value) {
	const amount = Number(value ?? 0);
	return new Intl.NumberFormat("es-CO", {
		style: "currency",
		currency: "COP",
		maximumFractionDigits: 0
	}).format(Number.isFinite(amount) ? amount : 0);
}

function historyNumber(value) {
	const amount = Number(value ?? 0);
	return Number.isFinite(amount) ? amount : 0;
}

function historyDate(value) {
	if (!value) return "Sin fecha";
	const date = new Date(value);
	return Number.isNaN(date.getTime())
		? "Sin fecha"
		: date.toLocaleString("es-CO", {day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit"});
}

function matchesCajaRange(value, range) {
	if (range === "all" || !value) return true;
	const date = new Date(value);
	if (Number.isNaN(date.getTime())) return true;
	const start = new Date();
	start.setHours(0, 0, 0, 0);
	if (range === "week") start.setDate(start.getDate() - 6);
	if (range === "month") start.setMonth(start.getMonth() - 1);
	return date >= start;
}

function renderCajaHistory() {
	const search = document.getElementById("cajaSearch").value.trim().toLowerCase();
	const range = document.getElementById("cajaRange").value;
	const statusFilter = document.getElementById("cajaStatusFilter").value;
	const visibleCajas = cajaHistory.filter(caja => {
		const status = String(caja.estado ?? "").trim().toLowerCase() === "abierta" ? "abierta" : "cerrada";
		return (statusFilter === "all" || status === statusFilter)
			&& matchesCajaRange(caja.fecha, range)
			&& (!search || String(caja.id).includes(search));
	});

	document.getElementById("cajaCount").textContent = `${visibleCajas.length} ${visibleCajas.length === 1 ? "caja" : "cajas"}`;
	const table = document.getElementById("historyTable");
	if (!visibleCajas.length) {
		table.innerHTML = `<tr><td colspan="${isCajaAdmin ? 10 : 9}" class="loading">${cajaHistory.length ? "No hay cajas que coincidan con los filtros." : "No hay cajas registradas."}</td></tr>`;
		return;
	}

	table.innerHTML = visibleCajas.map(caja => {
		const isOpen = String(caja.estado ?? "").trim().toLowerCase() === "abierta";
		const sales = cajaMovements.filter(movimiento => (
			Number(movimiento.id_caja) === Number(caja.id)
			&& movimiento.estado !== false
			&& historyNumber(movimiento.total) > 0
		));
		const expensesForCaja = cajaExpenses.filter(gasto => Number(gasto.id_caja) === Number(caja.id));
		const income = sales.length
			? sales.reduce((total, movimiento) => (
				total + Math.max(0, historyNumber(movimiento.total) - historyNumber(movimiento.domicilio))
			), 0)
			: historyNumber(caja.ingresos_efectivo)
				+ historyNumber(caja.ingresos_tarjeta)
				+ historyNumber(caja.ingresos_transferencia);
		const expenses = Math.max(
			expensesForCaja.reduce((total, gasto) => total + historyNumber(gasto.valor), 0),
			historyNumber(caja.egresos_efectivo)
				+ historyNumber(caja.egresos_tarjeta)
				+ historyNumber(caja.egresos_transferencia)
		);
		const tips = sales.length
			? sales.reduce((total, movimiento) => total + historyNumber(movimiento.propina), 0)
			: historyNumber(caja.total_propinas);
		const opening = historyNumber(caja.balance_inicial);
		const finalBalance = caja.balance_final == null
			? opening + income - expenses - tips
			: historyNumber(caja.balance_final);
		const actions = isCajaAdmin
			? isOpen
				? "—"
				: `<div class="caja-audit-actions">
					<button class="btn-secondary" type="button" data-recalculate-caja="${historyNumber(caja.id)}">Recalcular</button>
					<button class="btn-secondary" type="button" data-history-caja="${historyNumber(caja.id)}">Auditoría</button>
				</div>`
			: "";
		return `<tr>
			<td><strong>#${historyNumber(caja.id)}</strong></td>
			<td>${historyDate(caja.fecha)}</td>
			<td>${historyMoney(opening)}</td>
			<td>${historyMoney(income)}</td>
			<td>${historyMoney(expenses)}</td>
			<td>${historyMoney(tips)}</td>
			<td>${historyMoney(finalBalance)}</td>
			<td><span class="status-badge ${isOpen ? "open" : "closed"}">${isOpen ? "Abierta" : "Cerrada"}</span></td>
			<td>${isOpen ? "—" : `<a class="btn-secondary" href="/factura-cierre?id=${encodeURIComponent(caja.id)}">Ver comprobante</a>`}</td>
			${isCajaAdmin ? `<td>${actions}</td>` : ""}
		</tr>`;
	}).join("");
}

async function loadCajaHistory() {
	const token = localStorage.getItem("access_token");
	if (!token) {
		window.CabanaRoutes.navigate("/");
		return;
	}

	const message = document.getElementById("historyMessage");
	message.textContent = "";
	message.className = "caja-message";
	try {
		const [cajas, movimientos, gastos, user] = await Promise.all([
			requestHistoryData("/cajas/", token),
			requestHistoryData("/movimientos/", token),
			requestHistoryData("/gastos/", token),
			requestHistoryData("/auth/me", token)
		]);
		if (!Array.isArray(cajas) || !Array.isArray(movimientos) || !Array.isArray(gastos) || !user || typeof user !== "object") {
			throw new Error("El historial de cajas devolvió datos con un formato no válido.");
		}
		isCajaAdmin = user.role_name === "Administrador";
		document.getElementById("cajaAuditHeading").hidden = !isCajaAdmin;
		cajaHistory = cajas.slice().sort((first, second) => historyNumber(second.id) - historyNumber(first.id));
		cajaMovements = movimientos;
		cajaExpenses = gastos;
		renderCajaHistory();
	} catch (error) {
		message.textContent = error instanceof Error ? error.message : "No fue posible cargar el historial de cajas.";
		message.className = "caja-message error";
		document.getElementById("historyTable").innerHTML = '<tr><td colspan="9" class="loading">No se pudo cargar el historial.</td></tr>';
	}
}

async function requestHistoryData(path, token, options = {}) {
	const response = await fetch(`${CAJAS_HISTORY_API_URL}${path}`, {
		...options,
		headers: {"Authorization": `Bearer ${token}`, "Content-Type": "application/json"},
		cache: "no-store",
	});
	const raw = await response.text();
	let data = null;
	if (raw) {
		try {
			data = JSON.parse(raw);
		} catch {
			data = raw;
		}
	}
	if (!response.ok) {
		const detail = typeof data === "object" && data !== null ? data.detail || data.message : data;
		throw new Error(typeof detail === "string" ? detail : "No fue posible cargar el historial de cajas.");
	}
	return data;
}

function showRecalculateCajaModal(cajaId) {
	cajaRecalcularId = cajaId;
	document.getElementById("recalculateCajaDescription").textContent =
		`Se recalcularán los ingresos y el balance final de la caja #${cajaId} con sus movimientos y pagos. Se conservará el efectivo contado y quedará un registro de los valores anteriores y nuevos.`;
	document.getElementById("recalculateCajaPassword").value = "";
	document.getElementById("recalculateCajaError").hidden = true;
	document.getElementById("recalculateCajaModal").hidden = false;
	document.getElementById("recalculateCajaPassword").focus();
}

function closeRecalculateCajaModal() {
	document.getElementById("recalculateCajaModal").hidden = true;
	document.getElementById("recalculateCajaPassword").value = "";
	cajaRecalcularId = null;
}

function renderCajaAudit(records) {
	const container = document.getElementById("cajaAuditEntries");
	container.replaceChildren();
	if (!records.length) {
		const empty = document.createElement("p");
		empty.className = "caja-detail-empty";
		empty.textContent = "Esta caja todavía no tiene recálculos registrados.";
		container.append(empty);
		return;
	}

	records.forEach(record => {
		const entry = document.createElement("article");
		entry.className = "caja-audit-entry";
		const heading = document.createElement("h3");
		heading.textContent = `Recalculación #${record.id} · ${historyDate(record.fecha)}`;
		const actor = document.createElement("p");
		actor.textContent = `Administrador: ${record.usuario_username}`;
		const snapshots = document.createElement("div");
		snapshots.className = "caja-audit-snapshots";
		[
			["Antes", record.valores_anteriores],
			["Después", record.valores_nuevos]
		].forEach(([label, values]) => {
			const section = document.createElement("section");
			const title = document.createElement("h4");
			title.textContent = label;
			const details = document.createElement("pre");
			details.textContent = JSON.stringify(values, null, 2);
			section.append(title, details);
			snapshots.append(section);
		});
		entry.append(heading, actor, snapshots);
		container.append(entry);
	});
}

async function showCajaAudit(cajaId) {
	const container = document.getElementById("cajaAuditEntries");
	container.replaceChildren();
	const loading = document.createElement("p");
	loading.className = "caja-detail-empty";
	loading.textContent = "Cargando historial...";
	container.append(loading);
	document.getElementById("cajaAuditTitle").textContent = `Historial de recálculos · Caja #${cajaId}`;
	document.getElementById("cajaAuditModal").hidden = false;
	try {
		const records = await requestHistoryData(
			`/cajas/${encodeURIComponent(cajaId)}/recalculos`,
			localStorage.getItem("access_token")
		);
		if (!Array.isArray(records)) {
			throw new Error("El historial de auditoría devolvió un formato no válido.");
		}
		renderCajaAudit(records);
	} catch (error) {
		container.replaceChildren();
		const message = document.createElement("p");
		message.className = "caja-modal-error";
		message.textContent = error instanceof Error ? error.message : "No se pudo cargar el historial.";
		container.append(message);
	}
}

async function recalculateCaja() {
	const passwordInput = document.getElementById("recalculateCajaPassword");
	const errorMessage = document.getElementById("recalculateCajaError");
	const confirmButton = document.getElementById("confirmRecalculateCaja");
	if (!cajaRecalcularId || !passwordInput.value) {
		errorMessage.textContent = "Ingresa la contraseña del administrador para continuar.";
		errorMessage.hidden = false;
		return;
	}

	confirmButton.disabled = true;
	errorMessage.hidden = true;
	try {
		const cajaId = cajaRecalcularId;
		await requestHistoryData(
			`/cajas/${encodeURIComponent(cajaId)}/recalcular`,
			localStorage.getItem("access_token"),
			{
				method: "POST",
				body: JSON.stringify({password: passwordInput.value})
			}
		);
		closeRecalculateCajaModal();
		await loadCajaHistory();
		const message = document.getElementById("historyMessage");
		if (!message.classList.contains("error")) {
			message.textContent = `Caja #${cajaId} recalculada. Se guardó la auditoría de los valores anteriores y nuevos.`;
			message.className = "caja-message success";
		}
	} catch (error) {
		passwordInput.value = "";
		errorMessage.textContent = error instanceof Error ? error.message : "No se pudo recalcular la caja.";
		errorMessage.hidden = false;
	} finally {
		confirmButton.disabled = false;
	}
}

document.getElementById("cajaSearch").addEventListener("input", renderCajaHistory);
document.getElementById("cajaRange").addEventListener("change", renderCajaHistory);
document.getElementById("cajaStatusFilter").addEventListener("change", renderCajaHistory);
document.getElementById("historyTable").addEventListener("click", event => {
	if (!(event.target instanceof Element) || !isCajaAdmin) return;
	const recalculateButton = event.target.closest("[data-recalculate-caja]");
	if (recalculateButton) {
		showRecalculateCajaModal(Number(recalculateButton.dataset.recalculateCaja));
		return;
	}
	const historyButton = event.target.closest("[data-history-caja]");
	if (historyButton) showCajaAudit(Number(historyButton.dataset.historyCaja));
});
document.getElementById("cancelRecalculateCaja").addEventListener("click", closeRecalculateCajaModal);
document.getElementById("confirmRecalculateCaja").addEventListener("click", recalculateCaja);
document.getElementById("closeCajaAudit").addEventListener("click", () => {
	document.getElementById("cajaAuditModal").hidden = true;
});
document.getElementById("recalculateCajaModal").addEventListener("click", event => {
	if (event.target === event.currentTarget) closeRecalculateCajaModal();
});
document.getElementById("cajaAuditModal").addEventListener("click", event => {
	if (event.target === event.currentTarget) event.currentTarget.hidden = true;
});
document.addEventListener("keydown", event => {
	if (event.key === "Escape") {
		closeRecalculateCajaModal();
		document.getElementById("cajaAuditModal").hidden = true;
	}
});

loadCajaHistory();
