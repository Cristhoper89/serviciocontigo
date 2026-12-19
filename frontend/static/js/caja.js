const CAJA_API_URL = window.CabanaRoutes.apiBaseUrl;

let cajas = [];
let movimientos = [];
let gastos = [];
let pagos = [];

const money = value => new Intl.NumberFormat("es-CO", {
	style: "currency",
	currency: "COP",
	maximumFractionDigits: 0
}).format(numberValue(value));

function numberValue(value) {
	const number = Number(value ?? 0);
	return Number.isFinite(number) ? number : 0;
}

function cajaHeaders() {
	return {
		"Content-Type": "application/json",
		"Authorization": `Bearer ${localStorage.getItem("access_token") || ""}`
	};
}

async function apiCaja(path, options = {}) {
	const response = await fetch(`${CAJA_API_URL}${path}`, {
		...options,
		headers: {...cajaHeaders(), ...(options.headers || {})}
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
		const detail = typeof data === "object" && data !== null
			? data.detail || data.message
			: data;
		throw new Error(typeof detail === "string" ? detail : "No fue posible completar la solicitud.");
	}
	return data;
}

function showCajaMessage(message, type = "") {
	const element = document.getElementById("cajaMessage");
	element.textContent = message;
	element.className = `caja-message ${type}`;
}

function isCajaAbierta(caja) {
	return String(caja.estado ?? "").trim().toLowerCase() === "abierta";
}

function movementsForCaja(caja) {
	return movimientos.filter(movimiento => (
		Number(movimiento.id_caja) === Number(caja.id) &&
		movimiento.estado !== false &&
		numberValue(movimiento.total) > 0
	));
}

function expensesForCaja(caja) {
	return gastos.filter(gasto => Number(gasto.id_caja) === Number(caja.id));
}

function summarizeCaja(caja) {
	const sales = movementsForCaja(caja);
	const expenses = expensesForCaja(caja);
	const income = {efectivo: 0, tarjeta: 0, transferencia: 0, rappi: 0, otros: 0};
	const domicilios = sales.reduce((total, sale) => total + numberValue(sale.domicilio), 0);

	sales.forEach(sale => {
		const method = String(sale.metodo || "").trim().toLowerCase();
		const saleTotal = numberValue(sale.total);
		const delivery = numberValue(sale.domicilio);
		const saleIncome = Math.max(0, saleTotal - delivery);
		const salePayments = pagos.filter(payment => Number(payment.movimiento_id) === Number(sale.id));
		const paymentTotal = salePayments.reduce((total, payment) => total + numberValue(payment.valor), 0);

		if (paymentTotal > 0) {
			salePayments.forEach(payment => {
				const paymentIncome = numberValue(payment.valor);
				const paymentMethod = String(payment.metodo || "").trim().toLowerCase();
				if (paymentMethod === "efectivo") income.efectivo += paymentIncome;
				else if (paymentMethod === "tarjeta") income.tarjeta += paymentIncome;
				else if (paymentMethod === "transferencia") income.transferencia += paymentIncome;
				else if (paymentMethod === "rappi") income.rappi += paymentIncome;
				else income.otros += paymentIncome;
			});
			income.efectivo -= delivery;
		} else if (method === "efectivo") income.efectivo += saleIncome;
		else if (method === "tarjeta") {
			income.efectivo -= delivery;
			income.tarjeta += saleTotal;
		} else if (method === "transferencia") {
			income.efectivo -= delivery;
			income.transferencia += saleTotal;
		} else if (method === "rappi") {
			income.efectivo -= delivery;
			income.rappi += saleTotal;
		}
		else income.otros += saleIncome;
	});

	if (!sales.length) {
		income.efectivo = numberValue(caja.ingresos_efectivo);
		income.tarjeta = numberValue(caja.ingresos_tarjeta);
		income.transferencia = numberValue(caja.ingresos_transferencia);
	}

	const expense = {
		efectivo: numberValue(caja.egresos_efectivo),
		tarjeta: numberValue(caja.egresos_tarjeta),
		transferencia: numberValue(caja.egresos_transferencia),
		sinMetodo: 0
	};
	const expenseTotal = expenses.reduce((total, item) => total + numberValue(item.valor), 0);
	const classifiedExpenses = expense.efectivo + expense.tarjeta + expense.transferencia;
	expense.sinMetodo = Math.max(0, expenseTotal - classifiedExpenses);

	const totalIncome = income.efectivo + income.tarjeta + income.transferencia + income.rappi + income.otros;
	const totalExpenses = Math.max(expenseTotal, classifiedExpenses);
	const tips = sales.length
		? sales.reduce((total, sale) => total + numberValue(sale.propina), 0)
		: numberValue(caja.total_propinas);

	return {
		income,
		expense,
		totalIncome,
		domicilios,
		totalExpenses,
		tips,
		estimatedBalance: numberValue(caja.balance_inicial) + totalIncome - totalExpenses - tips
	};
}

function renderCaja(caja) {
	const status = document.getElementById("cajaStatus");
	const openButton = document.getElementById("abrirCajaButton");
	const closeButton = document.getElementById("cerrarCajaButton");
	const isOpen = Boolean(caja && isCajaAbierta(caja));

	if (!caja) {
		status.textContent = "Sin caja activa";
		status.className = "caja-status";
		openButton.hidden = false;
		closeButton.hidden = true;
		document.getElementById("balanceLabel").textContent = "Balance estimado";
		[
			"totalIngresos", "totalGastos", "balanceFinal", "ingresoEfectivo",
			"ingresoTransferencia", "ingresoTarjeta", "ingresoRappi", "ingresoOtros", "balanceInicial",
			"detalleGastos", "detallePropinas", "detalleDomicilios", "totalDescontado"
		].forEach(id => { document.getElementById(id).textContent = money(0); });
		return;
	}

	const summary = summarizeCaja(caja);
	const totalExpenses = summary.totalExpenses;
	const finalBalance = isOpen || caja.balance_final == null
		? summary.estimatedBalance
		: numberValue(caja.balance_final);

	document.getElementById("totalIngresos").textContent = money(summary.totalIncome);
	document.getElementById("totalGastos").textContent = money(totalExpenses);
	document.getElementById("balanceFinal").textContent = money(finalBalance);
	document.getElementById("balanceLabel").textContent = isOpen ? "Balance estimado" : "Balance final";
	document.getElementById("ingresoEfectivo").textContent = money(summary.income.efectivo);
	document.getElementById("ingresoTransferencia").textContent = money(summary.income.transferencia);
	document.getElementById("ingresoTarjeta").textContent = money(summary.income.tarjeta);
	document.getElementById("ingresoRappi").textContent = money(summary.income.rappi);
	document.getElementById("ingresoOtros").textContent = money(summary.income.otros);
	document.getElementById("balanceInicial").textContent = money(caja.balance_inicial);
	document.getElementById("detalleGastos").textContent = money(totalExpenses);
	document.getElementById("detallePropinas").textContent = money(summary.tips);
	document.getElementById("detalleDomicilios").textContent = money(summary.domicilios);
	document.getElementById("totalDescontado").textContent = money(totalExpenses + summary.tips);

	status.textContent = isOpen ? `Caja #${caja.id} · Abierta` : `Caja #${caja.id} · Cerrada`;
	status.className = `caja-status ${isOpen ? "open" : "closed"}`;
	openButton.hidden = isOpen;
	closeButton.hidden = !isOpen;
}

async function loadCajas() {
	const token = localStorage.getItem("access_token");
	if (!token) {
		window.CabanaRoutes.navigate("/");
		return;
	}

	showCajaMessage("");
	try {
		const [loadedCajas, loadedMovimientos, loadedGastos, loadedPagos] = await Promise.all([
			apiCaja("/cajas/"),
			apiCaja("/movimientos/"),
			apiCaja("/gastos/"),
			apiCaja("/metodo_pagos/")
		]);
		cajas = Array.isArray(loadedCajas) ? loadedCajas : [];
		movimientos = Array.isArray(loadedMovimientos) ? loadedMovimientos : [];
		gastos = Array.isArray(loadedGastos) ? loadedGastos : [];
		pagos = Array.isArray(loadedPagos) ? loadedPagos : [];

		const active = cajas.slice().sort((first, second) => numberValue(second.id) - numberValue(first.id)).find(isCajaAbierta);
		renderCaja(active || null);
		if (!active) showCajaMessage("No hay una caja abierta. Abre una nueva manualmente cuando estés listo.");
	} catch (error) {
		showCajaMessage(error instanceof Error ? error.message : "No fue posible cargar los datos de caja.", "error");
	}
}

if (window.lucide) window.lucide.createIcons();
loadCajas();
