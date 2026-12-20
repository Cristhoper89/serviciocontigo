const CASH_SPLIT_API_URL = window.CabanaRoutes.apiBaseUrl;
const CASH_SPLIT_DENOMINATIONS = [100000, 50000, 20000, 10000, 5000, 2000, 1000, 500, 200, 100, 50];
let cashSplitCajaId = null;
let cashSplitTipsTotal = 0;
let cashSplitSaving = false;
let cashSplitEmployeesData = [];

function cashSplitMoney(value) {
	return new Intl.NumberFormat("es-CO", {
		style: "currency",
		currency: "COP",
		maximumFractionDigits: 0
	}).format(Number(value) || 0);
}

function cashSplitHeaders() {
	return {
		"Content-Type": "application/json",
		"Authorization": `Bearer ${localStorage.getItem("access_token") || ""}`
	};
}

async function cashSplitRequest(path, options = {}) {
	const response = await fetch(`${CASH_SPLIT_API_URL}${path}`, {
		...options,
		headers: {...cashSplitHeaders(), ...(options.headers || {})}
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
		throw new Error(typeof detail === "string" ? detail : "No se pudo cargar el reparto de efectivo.");
	}
	return data;
}

function cashSplitDenominationLabel(value) {
	return cashSplitMoney(value);
}

function buildCashSplitDenominations() {
	document.getElementById("cashSplitDenominations").innerHTML = CASH_SPLIT_DENOMINATIONS.map(value => `
		<div class="cash-denomination">
			<label for="cashDenomination${value}">${cashSplitDenominationLabel(value)}</label>
			<input id="cashDenomination${value}" name="${value}" type="number" min="0" step="1" value="0" inputmode="numeric">
			<output id="cashValue${value}">${cashSplitMoney(0)}</output>
		</div>
	`).join("");
	CASH_SPLIT_DENOMINATIONS.forEach(value => {
		document.getElementById(`cashDenomination${value}`).addEventListener("input", updateCashSplitPreview);
	});
}

function cashSplitCounts() {
	return Object.fromEntries(CASH_SPLIT_DENOMINATIONS.map(value => {
		const input = document.getElementById(`cashDenomination${value}`);
		const count = Math.max(0, Math.floor(Number(input.value) || 0));
		input.value = String(count);
		document.getElementById(`cashValue${value}`).textContent = cashSplitMoney(value * count);
		return [String(value), count];
	}));
}

function cashSplitValue(counts) {
	return Object.entries(counts).reduce((total, [denomination, count]) => (
		total + Number(denomination) * Number(count)
	), 0);
}

function cashSplitTakeExactly(amount, counts) {
	const memo = new Map();
	function find(index, remaining) {
		if (remaining === 0) return Array(CASH_SPLIT_DENOMINATIONS.length - index).fill(0);
		if (index === CASH_SPLIT_DENOMINATIONS.length) return null;
		const key = `${index}:${remaining}`;
		if (memo.has(key)) return memo.get(key);

		const denomination = CASH_SPLIT_DENOMINATIONS[index];
		const maximum = Math.min(counts[String(denomination)] || 0, Math.floor(remaining / denomination));
		for (let quantity = maximum; quantity >= 0; quantity -= 1) {
			const rest = find(index + 1, remaining - quantity * denomination);
			if (rest !== null) {
				const result = [quantity, ...rest];
				memo.set(key, result);
				return result;
			}
		}
		memo.set(key, null);
		return null;
	}

	const result = find(0, amount);
	if (result === null) return null;
	return Object.fromEntries(CASH_SPLIT_DENOMINATIONS
		.map((denomination, index) => [String(denomination), result[index]])
		.filter(([, count]) => count > 0));
}

function cashSplitTakeUpTo(amount, counts) {
	let maximum = Math.min(Math.max(0, Math.floor(amount)), cashSplitValue(counts));
	maximum -= maximum % 50;
	for (let target = maximum; target >= 0; target -= 50) {
		const used = cashSplitTakeExactly(target, counts);
		if (used !== null) return used;
	}
	return {};
}

function cashSplitTakeBaseLow(amount, counts) {
	let target = Math.min(Math.max(0, Math.floor(amount)), cashSplitValue(counts));
	target -= target % 50;
	const ascending = [...CASH_SPLIT_DENOMINATIONS].reverse();
	const memo = new Map();

	function find(index, remaining) {
		if (remaining === 0) return Array(ascending.length - index).fill(0);
		if (index === ascending.length) return null;
		const key = `${index}:${remaining}`;
		if (memo.has(key)) return memo.get(key);
		const denomination = ascending[index];
		const maximum = Math.min(counts[String(denomination)] || 0, Math.floor(remaining / denomination));
		for (let quantity = maximum; quantity >= 0; quantity -= 1) {
			const rest = find(index + 1, remaining - quantity * denomination);
			if (rest !== null) {
				const result = [quantity, ...rest];
				memo.set(key, result);
				return result;
			}
		}
		memo.set(key, null);
		return null;
	}

	for (let objective = target; objective >= 0; objective -= 50) {
		const result = find(0, objective);
		if (result !== null) {
			return Object.fromEntries(ascending
				.map((denomination, index) => [String(denomination), result[index]])
				.filter(([, count]) => count > 0));
		}
	}
	return {};
}

function cashSplitPlan(counts, baseWanted, employees) {
	const available = {...counts};
	const totalCash = cashSplitValue(available);
	const targetShare = Math.floor(cashSplitTipsTotal / employees);
	let perEmployee = Math.floor(Math.min(targetShare, Math.floor(totalCash / employees)) / 50) * 50;
	let employeePayments = [];
	const salaries = cashSplitEmployeesData.slice(0, employees).map(employee =>
		Math.max(0, Math.floor(Number(employee?.sueldo) || 0))
	);

	while (perEmployee > 0) {
		const trial = {...available};
		const proposed = [];
		for (let employee = 1; employee <= employees; employee += 1) {
			const payment = perEmployee + salaries[employee - 1];
			const used = cashSplitTakeExactly(payment, trial);
			if (used === null) break;
			Object.entries(used).forEach(([denomination, count]) => {
				trial[denomination] -= count;
			});
			proposed.push({
				employee,
				monto: perEmployee,
				sueldo: salaries[employee - 1],
				pagoCompleto: payment,
				denominaciones: used
			});
		}
		if (proposed.length === employees) {
			employeePayments = proposed;
			Object.assign(available, trial);
			break;
		}
		perEmployee -= 50;
	}
	if (perEmployee === 0) {
		const trial = {...available};
		employeePayments = [];
		for (let employee = 1; employee <= employees; employee += 1) {
			const salary = salaries[employee - 1];
			const used = salary > 0 ? cashSplitTakeExactly(salary, trial) : {};
			if (used === null) {
				employeePayments.push({employee, monto: 0, sueldo: salary, pagoCompleto: salary, denominaciones: {}});
				continue;
			}
			Object.entries(used).forEach(([denomination, count]) => {
				trial[denomination] -= count;
			});
			employeePayments.push({employee, monto: 0, sueldo: salary, pagoCompleto: salary, denominaciones: used});
		}
		Object.assign(available, trial);
	}

	const paidTips = perEmployee * employees;
	const tipsLeft = Math.max(0, cashSplitTipsTotal - paidTips);
	const tipsBreakdown = cashSplitTakeUpTo(tipsLeft, available);
	Object.entries(tipsBreakdown).forEach(([denomination, count]) => {
		available[denomination] -= count;
	});
	const reservedTips = cashSplitValue(tipsBreakdown);
	const baseTarget = Math.min(baseWanted, cashSplitValue(available));
	const baseBreakdown = cashSplitTakeBaseLow(baseTarget, available);
	Object.entries(baseBreakdown).forEach(([denomination, count]) => {
		available[denomination] -= count;
	});
	const actualBase = cashSplitValue(baseBreakdown);

	return {
		totalCash,
		perEmployee,
		paidTips,
		tipsLeft,
		actualBase,
		baseShortfall: Math.max(0, baseWanted - actualBase),
		employeePayments,
		baseBreakdown,
		tipsBreakdown,
		tipsPendingCash: Math.max(0, tipsLeft - reservedTips),
		ownerCash: Math.max(0, cashSplitValue(available) - Math.max(0, tipsLeft - reservedTips)),
		ownerBreakdown: available
	};
}

function cashSplitBreakdownText(counts) {
	const entries = CASH_SPLIT_DENOMINATIONS
		.map(denomination => [String(denomination), Number(counts[String(denomination)] || 0)])
		.filter(([, count]) => count > 0)
		.map(([denomination, count]) => `${cashSplitMoney(denomination)} × ${count}`);
	return entries.length ? entries.join(" · ") : "No hay unidades disponibles.";
}

function syncCashSplitEmployees() {
	const employees = Math.max(1, Math.floor(Number(document.getElementById("cashSplitEmployees").value) || 1));
	document.getElementById("cashSplitEmployees").value = String(employees);
	while (cashSplitEmployeesData.length < employees) {
		cashSplitEmployeesData.push({nombre: `Empleado ${cashSplitEmployeesData.length + 1}`, sueldo: 0});
	}
	cashSplitEmployeesData.length = employees;

	document.getElementById("cashSplitEmployeesData").innerHTML = cashSplitEmployeesData.map((employee, index) => `
		<div class="cash-split-employee-field">
			<label>Nombre
				<input type="text" maxlength="100" data-employee-name="${index}" value="${String(employee.nombre).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;")}">
			</label>
			<label>Sueldo
				<input type="number" min="0" step="1" inputmode="numeric" data-employee-salary="${index}" value="${employee.sueldo || 0}">
			</label>
		</div>
	`).join("");

	document.querySelectorAll("[data-employee-name]").forEach(input => {
		input.addEventListener("input", () => {
			cashSplitEmployeesData[Number(input.dataset.employeeName)].nombre = input.value.trim();
			updateCashSplitPreview();
		});
	});
	document.querySelectorAll("[data-employee-salary]").forEach(input => {
		input.addEventListener("input", () => {
			cashSplitEmployeesData[Number(input.dataset.employeeSalary)].sueldo =
				Math.max(0, Math.floor(Number(input.value) || 0));
			updateCashSplitPreview();
		});
	});
}

function updateCashSplitPreview() {
	const counts = cashSplitCounts();
	const base = Math.max(0, Math.floor(Number(document.getElementById("cashSplitBase").value) || 0));
	const employees = Math.max(1, Math.floor(Number(document.getElementById("cashSplitEmployees").value) || 1));
	const plan = cashSplitPlan(counts, base, employees);

	document.getElementById("cashSplitTips").textContent = cashSplitMoney(cashSplitTipsTotal);
	document.getElementById("cashSplitCashTotal").textContent = cashSplitMoney(plan.totalCash);
	document.getElementById("cashSplitPerEmployee").textContent = cashSplitMoney(plan.perEmployee);
	document.getElementById("cashSplitTipsPaid").textContent = cashSplitMoney(plan.paidTips);
	document.getElementById("cashSplitTipsLeft").textContent = cashSplitMoney(plan.tipsLeft);
	document.getElementById("cashSplitBaseActual").textContent = cashSplitMoney(plan.actualBase);
	document.getElementById("cashSplitOwner").textContent = cashSplitMoney(plan.ownerCash);
	document.getElementById("cashSplitEmployeeDetails").innerHTML = plan.employeePayments.map(payment => `
		<div class="cash-split-employee">
			<span>${cashSplitEmployeesData[payment.employee - 1]?.nombre || `Empleado ${payment.employee}`}<small>Propina: ${cashSplitMoney(payment.monto)} · Sueldo: ${cashSplitMoney(payment.sueldo)}</small><strong>Pago completo: ${cashSplitMoney(payment.pagoCompleto)}</strong></span>
			<span>${cashSplitBreakdownText(payment.denominaciones)}</span>
		</div>
	`).join("");
	document.getElementById("cashSplitBaseDetails").textContent = cashSplitBreakdownText(plan.baseBreakdown);
	document.getElementById("cashSplitTipsDetails").textContent = cashSplitBreakdownText(plan.tipsBreakdown);
	document.getElementById("cashSplitTipsPending").textContent = plan.tipsPendingCash > 0
		? `${cashSplitMoney(plan.tipsPendingCash)} de propina no se pudo separar en denominaciones; se descuenta del efectivo para el negocio.`
		: "";
	document.getElementById("cashSplitOwnerDetails").textContent = cashSplitBreakdownText(plan.ownerBreakdown);

	const warnings = [];
	if (plan.baseShortfall > 0) {
		warnings.push(`No se puede dejar toda la base solicitada: faltan ${cashSplitMoney(plan.baseShortfall)} en denominaciones disponibles.`);
	}
	if (plan.tipsPendingCash > 0) {
		warnings.push(`No se pudo separar físicamente toda la propina no repartida: ${cashSplitMoney(plan.tipsPendingCash)} quedan pendientes y ya se descuentan del efectivo para el negocio.`);
	}
	const warning = document.getElementById("cashSplitWarning");
	warning.textContent = warnings.join(" ");
	warning.hidden = warnings.length === 0;
}

function fillCashSplitForm(data) {
	if (data.guardado) {
		CASH_SPLIT_DENOMINATIONS.forEach(value => {
			document.getElementById(`cashDenomination${value}`).value = String(data.conteo[String(value)] || 0);
		});
		document.getElementById("cashSplitBase").value = String(data.base_deseada || 0);
		document.getElementById("cashSplitEmployees").value = String(data.cantidad_empleados || 1);
	}
	const savedEmployees = Array.isArray(data.pagos_empleados) ? data.pagos_empleados : [];
	const employees = Math.max(1, Number(document.getElementById("cashSplitEmployees").value) || 1);
	cashSplitEmployeesData = Array.from({length: employees}, (_, index) => ({
		nombre: String(savedEmployees[index]?.nombre || `Empleado ${index + 1}`),
		sueldo: Math.max(0, Number(savedEmployees[index]?.sueldo) || 0)
	}));
	syncCashSplitEmployees();
	document.getElementById("cashSplitTips").textContent = cashSplitMoney(cashSplitTipsTotal);
	updateCashSplitPreview();
	document.getElementById("cashSplitForm").hidden = false;
	document.getElementById("cashSplitStatus").hidden = true;
	document.getElementById("cashSplitPrint").disabled = false;
}

async function loadCashSplit() {
	if (!localStorage.getItem("access_token")) {
		window.CabanaRoutes.navigate("/");
		return;
	}
	const params = new URLSearchParams(window.location.search);
	cashSplitCajaId = params.get("id");
	if (!cashSplitCajaId || !/^\d+$/.test(cashSplitCajaId)) {
		document.getElementById("cashSplitStatus").textContent = "El ID de caja no es válido.";
		document.getElementById("cashSplitStatus").classList.add("error");
		return;
	}
	document.getElementById("cashSplitTitle").textContent = `Reparto de efectivo · Caja #${cashSplitCajaId}`;
	document.getElementById("cashSplitBack").href = `/factura-cierre?id=${encodeURIComponent(cashSplitCajaId)}`;
	buildCashSplitDenominations();
	try {
		const data = await cashSplitRequest(`/cajas/${encodeURIComponent(cashSplitCajaId)}/reparto-efectivo`);
		cashSplitTipsTotal = Number(data.propinas_total) || 0;
		fillCashSplitForm(data);
	} catch (error) {
		document.getElementById("cashSplitStatus").textContent = error instanceof Error
			? error.message
			: "No fue posible cargar el reparto de efectivo.";
		document.getElementById("cashSplitStatus").classList.add("error");
	}
}

async function saveCashSplit(event) {
	event.preventDefault();
	if (cashSplitSaving) return;
	const counts = cashSplitCounts();
	const baseWanted = Math.max(0, Math.floor(Number(document.getElementById("cashSplitBase").value) || 0));
	const employees = Math.max(1, Math.floor(Number(document.getElementById("cashSplitEmployees").value) || 1));
	const button = document.getElementById("cashSplitSave");
	const message = document.getElementById("cashSplitMessage");
	cashSplitSaving = true;
	button.disabled = true;
	button.textContent = "Guardando...";
	message.textContent = "";
	message.className = "cash-split-message";
	try {
		const data = await cashSplitRequest(`/cajas/${encodeURIComponent(cashSplitCajaId)}/reparto-efectivo`, {
			method: "PUT",
			body: JSON.stringify({
				cantidades: counts,
				base_deseada: baseWanted,
				cantidad_empleados: employees,
				empleados: cashSplitEmployeesData
			})
		});
		cashSplitTipsTotal = Number(data.propinas_total) || 0;
		fillCashSplitForm(data);
		message.textContent = "Distribución guardada para esta caja.";
		message.classList.add("success");
	} catch (error) {
		message.textContent = error instanceof Error ? error.message : "No fue posible guardar la distribución.";
		message.classList.add("error");
	} finally {
		cashSplitSaving = false;
		button.disabled = false;
		button.textContent = "Guardar distribución";
	}
}

document.getElementById("cashSplitBase").addEventListener("input", updateCashSplitPreview);
document.getElementById("cashSplitEmployees").addEventListener("input", () => {
	syncCashSplitEmployees();
	updateCashSplitPreview();
});
document.getElementById("cashSplitForm").addEventListener("submit", saveCashSplit);
document.getElementById("cashSplitPrint").addEventListener("click", () => window.print());

loadCashSplit();
