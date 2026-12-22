'use strict'

// Boardings per line and hour, from automatic passenger counts matched to GTFS stop times.
//
//     node examples/passenger-counts/index.js

const {join} = require('path')
const parseTime = require('../../parse-time')
const config = require(process.argv[2] || join(__dirname, 'config.json'))

const fetchCounts = async (line) => {
	const rows = []
	for (let page = 1; ; page++) {
		const query = new URLSearchParams({
			line, date: config.serviceDate, page, limit: config.api.pageSize,
		})
		const res = await fetch(`${config.api.url}/counts?${query}`, {
			headers: {'X-Api-Key': config.api.apiKey, accept: 'application/json'},
			signal: AbortSignal.timeout(config.api.timeoutMs),
		})
		if (!res.ok) throw new Error(`${line}: ${res.status} ${await res.text()}`)
		const body = await res.json()
		rows.push(...body.counts)
		if (page >= body.pages) return rows
	}
}

const hourOf = (departureTime) => {
	const {hours} = parseTime(departureTime)
	return hours
}

const aggregate = (rows) => {
	const hours = new Array(24).fill(null).map(() => ({boardings: 0, alightings: 0}))
	for (const row of rows) {
		const hour = hours[hourOf(row.departure_time)]
		hour.boardings += row.boardings
		hour.alightings += row.alightings
	}
	return hours
}

;(async () => {
	for (const line of config.lines) {
		const hours = aggregate(await fetchCounts(line))
		console.log(line)
		hours.forEach(({boardings, alightings}, hour) => {
			if (hour < config.buckets.firstHour || boardings < config.output.minBoardings) return
			console.log(`  ${String(hour).padStart(2, '0')}:00  ${String(boardings).padStart(5)} / ${String(alightings).padStart(5)}`)
		})
	}
})()
.catch((err) => {
	console.error(err)
	process.exit(1)
})
