const RECEIPT_API_URL = window.CabanaRoutes.apiBaseUrl;

function receiptMoney(value) {
	if (value === null || value === undefined || value === "") return "No disponible";
	const amount = Number(value ?? 0);
	if (!Number.isFinite(amount)) return "No disponible";
	return new Intl.NumberFormat("es-CO", {
		style: "currency",
		currency: "COP",
		maximumFractionDigits: 0
	}).format(amount);
}

function receiptNumber(value) {
	const amount = Number(value ?? 0);
	return Number.isFinite(amount) ? amount : 0;
}

function receiptDenominations(value) {
	const denominations = value && typeof value === "object" ? value : {};
	const entries = Object.entries(denominations)
		.map(([denomination, count]) => [Number(denomination), Number(count)])
		.filter(([denomination, count]) => denomination > 0 && count > 0)
		.sort((first, second) => second[0] - first[0])
		.map(([denomination, count]) => `${receiptMoney(denomination)} × ${count}`);
	return entries.length ? entries.join(" · ") : "No asignado";
}

function renderCashSplit(split) {
	const link = document.getElementById("receiptCashSplit");
	link.href = `/repartir-efectivo?id=${encodeURIComponent(split.caja_id)}`;
	link.hidden = false;
	if (!split.guardado) return;

	document.getElementById("receiptSplitCashCount").textContent = receiptMoney(split.efectivo_contado);
	document.getElementById("receiptSplitPerEmployee").textContent =
		`${receiptMoney(split.propina_por_empleado)} × ${split.cantidad_empleados}`;
	document.getElementById("receiptSplitTipsPaid").textContent = receiptMoney(split.propinas_repartidas);
	document.getElementById("receiptSplitTipsLeft").textContent = receiptMoney(split.propinas_sin_repartir);
	document.getElementById("receiptSplitBase").textContent =
		`${receiptMoney(split.base_deseada)} / ${receiptMoney(split.base_asignada)}`;
	document.getElementById("receiptSplitOwner").textContent = receiptMoney(split.efectivo_negocio);
	document.getElementById("receiptSplitEmployeeDetails").textContent =
		(split.pagos_empleados || [])
			.map(payment => `Empleado ${payment.empleado}: ${receiptMoney(payment.monto)} (${receiptDenominations(payment.denominaciones)})`)
			.join(" · ");
	document.getElementById("receiptSplitBaseDetails").textContent =
		`Base: ${receiptDenominations(split.base_denominaciones)}`;
	document.getElementById("receiptSplitTipsDetails").textContent =
		`Propina sin repartir separada: ${receiptDenominations(split.propinas_denominaciones)}`;
	document.getElementById("receiptSplitTipsPending").textContent =
		Number(split.propina_pendiente_efectivo) > 0
			? `${receiptMoney(split.propina_pendiente_efectivo)} no se pudo separar en denominaciones y se descuenta del efectivo para el negocio.`
			: "La propina no repartida cuenta con efectivo reservado.";
	document.getElementById("receiptSplitOwnerDetails").textContent =
		`Billetes y monedas sin asignar: ${receiptDenominations(split.efectivo_negocio_denominaciones)}`;
	document.getElementById("receiptCashSplitSummary").hidden = false;
}

function receiptHeaders() {
	return {
		"Content-Type": "application/json",
		"Authorization": `Bearer ${localStorage.getItem("access_token") || ""}`
	};
}

async function receiptRequest(path) {
	const response = await fetch(`${RECEIPT_API_URL}${path}`, {headers: receiptHeaders()});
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
		throw new Error(typeof detail === "string" ? detail : "No fue posible cargar el comprobante.");
	}
	return data;
}

function receiptDate(value) {
	if (!value) return null;
	const raw = String(value);
	if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
		const [year, month, day] = raw.split("-");
		return {text: `${day}/${month}/${year}`, hasTime: false};
	}
	const parsed = new Date(raw);
	if (Number.isNaN(parsed.getTime())) return null;
	return {
		text: new Intl.DateTimeFormat("es-CO", {
			dateStyle: "short",
			timeStyle: "medium",
			timeZone: "America/Bogota"
		}).format(parsed),
		hasTime: true
	};
}

function companyDetail(value) {
	const text = String(value ?? "").trim();
	const normalized = text.toLocaleLowerCase("es-CO");
	if (!text || ["nit", "direccion", "dirección", "telefono", "teléfono", "correo"].includes(normalized)) {
		return null;
	}
	if (/@example\.(com|net|org)$/i.test(text)) return null;
	return text;
}

function renderReceipt(report, companies, cashSplit) {
	const company = Array.isArray(companies) ? companies[0] : null;
	const box = report.caja;
	const opening = receiptNumber(box.balance_inicial);
	const cashSales = receiptNumber(report.venta_efectivo);
	const cardSales = receiptNumber(report.venta_tarjeta);
	const transferSales = receiptNumber(report.venta_transferencia);
	const rappiSales = receiptNumber(report.venta_rappi);
	const netSales = receiptNumber(report.ventas);
	const domicilios = receiptNumber(report.domicilios);
	const tips = receiptNumber(report.propinas);
	const discounts = receiptNumber(report.descuentos);
	const expenses = receiptNumber(report.gastos);
	const cashExpenses = receiptNumber(box.egresos_efectivo);
	const cardExpenses = receiptNumber(box.egresos_tarjeta);
	const transferExpenses = receiptNumber(box.egresos_transferencia);
	const classifiedExpenses = cashExpenses + cardExpenses + transferExpenses;
	const countedCash = receiptNumber(box.efectivo_contado);
	const reportedDifference = box.diferencia_caja == null ? null : receiptNumber(box.diferencia_caja);
	const calculatedDifference = box.efectivo_contado == null
		? null
		: countedCash - receiptNumber(report.balance_final);
	const openedAt = receiptDate(box.fecha_apertura || box.fecha);
	const closedAt = receiptDate(box.fecha_cierre);
	const printedAt = new Intl.DateTimeFormat("es-CO", {
		dateStyle: "short",
		timeStyle: "medium",
		timeZone: "America/Bogota"
	}).format(new Date());
	const companyName = companyDetail(company && company.nombre);
	const businessDetails = company
		? [
			companyDetail(company.NIT) && `NIT: ${companyDetail(company.NIT)}`,
			companyDetail(company.direccion),
			companyDetail(company.telefono),
			companyDetail(company.correo)
		]
			.filter(Boolean)
			.join(" · ")
		: "";
	const operator = report.usuario_cierre;
	const operatorName = operator
		? [operator.nombre || operator.username, operator.email].filter(Boolean).join(" · ")
		: null;

	document.getElementById("companyName").textContent = companyName || "Comprobante de cierre de caja";
	document.getElementById("companyDetails").textContent = businessDetails;
	document.getElementById("receiptCashId").textContent = String(box.id);
	document.getElementById("receiptOpenedAt").textContent = openedAt ? openedAt.text : "No registrado";
	document.getElementById("receiptClosedAt").textContent = closedAt ? closedAt.text : "No registrado";
	document.getElementById("receiptPrintedAt").textContent = printedAt;
	document.getElementById("receiptOperator").textContent = operatorName || "No registrado";
	document.getElementById("receiptOpening").textContent = receiptMoney(opening);
	document.getElementById("receiptCashSales").textContent = receiptMoney(cashSales);
	document.getElementById("receiptCardSales").textContent = receiptMoney(cardSales);
	document.getElementById("receiptTransferSales").textContent = receiptMoney(transferSales);
	document.getElementById("receiptRappiSales").textContent = receiptMoney(rappiSales);
	document.getElementById("receiptSales").textContent = receiptMoney(netSales);
	document.getElementById("receiptTips").textContent = receiptMoney(tips);
	document.getElementById("receiptDomicilios").textContent = report.domicilios === null
		? "No registrado"
		: receiptMoney(domicilios);
	document.getElementById("receiptDiscounts").textContent = receiptMoney(discounts);
	document.getElementById("receiptExpenses").textContent = receiptMoney(expenses);
	document.getElementById("receiptBalance").textContent = receiptMoney(report.balance_final);

	document.getElementById("receiptCalcCashSales").textContent = receiptMoney(cashSales);
	document.getElementById("receiptCalcCardSales").textContent = receiptMoney(cardSales);
	document.getElementById("receiptCalcTransferSales").textContent = receiptMoney(transferSales);
	document.getElementById("receiptCalcRappiSales").textContent = receiptMoney(rappiSales);
	document.getElementById("receiptSalesSumFormula").textContent =
		`${receiptMoney(cashSales)} + ${receiptMoney(cardSales)} + ${receiptMoney(transferSales)} + ${receiptMoney(rappiSales)} = ${receiptMoney(cashSales + cardSales + transferSales + rappiSales)}`;
	document.getElementById("receiptCalcDomicilios").textContent =
		report.domicilios === null ? "No registrado" : receiptMoney(domicilios);
	document.getElementById("receiptCalcDiscounts").textContent =
		report.descuentos === null ? "No registrado" : receiptMoney(discounts);
	document.getElementById("receiptCashExpenses").textContent = receiptMoney(cashExpenses);
	document.getElementById("receiptCardExpenses").textContent = receiptMoney(cardExpenses);
	document.getElementById("receiptTransferExpenses").textContent = receiptMoney(transferExpenses);
	document.getElementById("receiptExpensesFormula").textContent =
		`${receiptMoney(expenses)} (el mayor entre gastos registrados y gastos clasificados por método: ${receiptMoney(classifiedExpenses)})`;
	document.getElementById("receiptBalanceFormula").textContent =
		`Balance inicial ${receiptMoney(opening)} + ventas netas ${receiptMoney(netSales)} - gastos ${receiptMoney(expenses)} - propinas ${receiptMoney(tips)} = ${receiptMoney(report.balance_final)}`;
	document.getElementById("receiptCalcNetSales").textContent = receiptMoney(netSales);
	document.getElementById("receiptCalcExpenses").textContent = receiptMoney(expenses);
	document.getElementById("receiptCalcTips").textContent = receiptMoney(tips);
	document.getElementById("receiptCalcBalance").textContent = receiptMoney(report.balance_final);
	document.getElementById("receiptCashCounted").textContent =
		box.efectivo_contado == null ? "No registrado" : receiptMoney(countedCash);
	document.getElementById("receiptCashDifference").textContent =
		reportedDifference == null
			? (calculatedDifference == null ? "No registrado" : receiptMoney(calculatedDifference))
			: receiptMoney(reportedDifference);

	const differenceStatus = reportedDifference ?? calculatedDifference;
	const differenceElement = document.getElementById("receiptDifferenceStatus");
	if (differenceStatus == null) {
		differenceElement.textContent = "No se registró el conteo físico ni una diferencia.";
		differenceElement.className = "receipt-note";
	} else if (differenceStatus === 0) {
		differenceElement.textContent = "Cuadrado: el efectivo contado coincide con el balance esperado.";
		differenceElement.className = "receipt-note receipt-note-ok";
	} else if (differenceStatus > 0) {
		differenceElement.textContent = "Sobrante: el efectivo contado es mayor que el balance esperado.";
		differenceElement.className = "receipt-note";
	} else {
		differenceElement.textContent = "Faltante: el efectivo contado es menor que el balance esperado.";
		differenceElement.className = "receipt-note receipt-note-warning";
	}
	document.getElementById("receiptNotes").textContent =
		String(box.notas_cierre || "").trim() || "Sin notas registradas.";
	document.getElementById("receiptFirstInvoice").textContent = report.factura_inicial ?? "No registrado";
	document.getElementById("receiptLastInvoice").textContent = report.factura_final ?? "No registrado";

	document.getElementById("receipt").hidden = false;
	document.getElementById("receiptStatus").hidden = true;
	document.getElementById("printReceipt").disabled = false;
	renderCashSplit(cashSplit);
}

async function loadReceipt() {
	if (!localStorage.getItem("access_token")) {
		window.CabanaRoutes.navigate("/");
		return;
	}
	const cajaId = new URLSearchParams(window.location.search).get("id");
	if (!cajaId || !/^\d+$/.test(cajaId)) {
		document.getElementById("receiptStatus").textContent = "El ID de caja no es válido.";
		return;
	}
	try {
		const [report, companies, cashSplit] = await Promise.all([
			receiptRequest(`/cajas/${encodeURIComponent(cajaId)}/comprobante`),
			receiptRequest("/empresas/"),
			receiptRequest(`/cajas/${encodeURIComponent(cajaId)}/reparto-efectivo`)
		]);
		renderReceipt(report, companies, cashSplit);
	} catch (error) {
		document.getElementById("receiptStatus").textContent = error instanceof Error
			? error.message
			: "No fue posible cargar el comprobante.";
	}
}

const receiptPrintPageStyle = document.createElement("style");
document.head.appendChild(receiptPrintPageStyle);

document.getElementById("printReceipt").addEventListener("click", () => {
	const receipt = document.getElementById("receipt");
	const details = receipt.querySelectorAll("details");
	details.forEach(detail => {
		detail.dataset.printOpen = detail.open ? "1" : "0";
		detail.open = true;
	});
	receipt.classList.add("receipt-print-measure");
	const contentHeightMm = receipt.getBoundingClientRect().height * 25.4 / 96;
	receipt.classList.remove("receipt-print-measure");

	const pageHeightMm = Math.ceil(contentHeightMm + 8);
	receiptPrintPageStyle.textContent = `@media print { @page { size: 80mm ${pageHeightMm}mm; margin: 4mm; } }`;
	window.print();
});

window.addEventListener("afterprint", () => {
	receiptPrintPageStyle.textContent = "";
	document.querySelectorAll("#receipt details").forEach(detail => {
		detail.open = detail.dataset.printOpen === "1";
		delete detail.dataset.printOpen;
	});
});

loadReceipt();
