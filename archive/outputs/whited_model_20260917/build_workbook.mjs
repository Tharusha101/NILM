import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';
const root='C:/Users/User/NILM';
const out=path.join(root,'archive/outputs/whited_model_20260917');
const reports=path.join(root,'kettle_validation_lab/whited_model/reports');
const report=JSON.parse(await fs.readFile(path.join(reports,'report.json'),'utf8'));
const wb=Workbook.create();
const summary=wb.worksheets.add('Results');
summary.showGridLines=false;
summary.getRange('A2').values=[['WHITED model evaluation']];
summary.getRange('A2:E2').format.font={name:'Arial',size:15,bold:true};
const metrics=[['Metric','Value'],['Source recordings',report.source_recordings],['Usable recordings',report.usable_recordings],
['Included recordings',report.included_recordings],['Classes',report.classes.length],['Training recordings',report.split_counts.train],
['Validation recordings',report.split_counts.validation],['Test recordings',report.split_counts.test],
['Test accuracy',report.test_accuracy],['Test macro F1',report.test_macro_f1],
['Accepted test predictions',report.test_accepted_count],['Rejected test predictions',report.test_rejected_count],
['Accepted accuracy',report.test_accepted_accuracy],['Accepted coverage',report.test_accepted_count/report.split_counts.test]];
summary.getRange(`A4:B${3+metrics.length}`).values=metrics;
summary.getRange('B12:B13').setNumberFormat('0.0%');summary.getRange('B16:B17').setNumberFormat('0.0%');
const perClass=[['Appliance','Precision','Recall','F1','Test records'],...report.classes.map(c=>{const v=report.classification_report[c];return[c,v.precision,v.recall,v['f1-score'],v.support];})];
summary.getRange(`A20:E${19+perClass.length}`).values=perClass;
summary.getRange('B21:D29').setNumberFormat('0.0%');
summary.getRange('A4:B4').format={fill:'#24445C',font:{bold:true,color:'#FFFFFF'}};
summary.getRange('A20:E20').format={fill:'#24445C',font:{bold:true,color:'#FFFFFF'}};
summary.getRange('A4:A30').format.columnWidth=31;
summary.getRange('B4:E30').format.columnWidth=17;
summary.getRange('A4:E30').format.rowHeight=22;
summary.getRange('A32').values=[['Baseline only; hardware accuracy unverified.']];
summary.getRange('A33').values=[['One unseen appliance-model group per class in the test set.']];
summary.getRange('A34').values=[['Accepted accuracy excludes 50 rejected events; see coverage.']];

const stringColumns=new Set(['source_file','sha256','label','model','group','region','kit','timestamp','status','reason','split','actual','candidate','correct','instance','recorded_timestamp','quality_flags']);
const inspections=[];
for(const [name,file] of [['TrainingData','training_features.csv'],['AllRecordings','whited_features.csv'],['Predictions','predictions.csv'],['KettleSummary',path.join(root,'kettle_validation_lab/public_comparison/reports/whited_features.csv')]]) {
  const csv=await fs.readFile(path.isAbsolute(file)?file:path.join(reports,file),'utf8');
  const imported=await Workbook.fromCSV(csv,{sheetName:'Import'});
  const values=imported.worksheets.getItemAt(0).getUsedRange().values;
  const headers=values[0];
  for(let r=1;r<values.length;r++)for(let c=0;c<headers.length;c++){
    if(values[r][c]==='' || values[r][c]===null)values[r][c]=null;
    else if(!stringColumns.has(headers[c]) && Number.isFinite(Number(values[r][c])))values[r][c]=Number(values[r][c]);
  }
  const sheet=wb.worksheets.add(name);sheet.showGridLines=false;
  sheet.getRangeByIndexes(0,0,values.length,headers.length).values=values;
  sheet.getUsedRange().format.font={name:'Arial',size:10};
  sheet.getUsedRange().format.columnWidth=23;
  sheet.getUsedRange().format.rowHeight=19;
  sheet.getRangeByIndexes(0,0,1,headers.length).format={fill:'#24445C',font:{bold:true,color:'#FFFFFF'},rowHeight:30};
  sheet.getRangeByIndexes(0,0,values.length,1).format.columnWidth=65;
  for(let c=0;c<headers.length;c++)if(!stringColumns.has(headers[c]))sheet.getRangeByIndexes(1,c,values.length-1,1).setNumberFormat('0.000000');
  sheet.freezePanes.freezeRows(1);sheet.freezePanes.freezeColumns(1);
  sheet.tables.add(sheet.getUsedRange().address,true,`${name}Table`);
  inspections.push({sheet:name,rows:values.length-1,columns:headers.length});
}
const notes=wb.worksheets.add('SourcesAndScope');notes.showGridLines=false;
const sourceRows=[['Topic','Details'],
['Source','Local WHITED DATEN main folder: 1,339 original FLAC recordings. Hashes are in source_manifest.json.'],
['Original authors','WHITED: https://www.cs.cit.tum.de/en/dis/resources/whited/ ; https://nilmworkshop.org/2016/proceedings/Poster_ID18.pdf'],
['Features','4 kHz resampling; 200 ms window 300 ms after block-estimated onset; eight current features; float Goertzel search 49-51 Hz.'],
['Channel assignment','Inferred channel 0 voltage and channel 1 current; raw recordings preserved. Physical scale factors come from local _readme.txt.'],
['Training scope','Only classes with at least three usable appliance-model filename groups. One group per class for validation and one for testing.'],
['Small test','Only 80 recordings, with repeated starts of nine held-out model groups. These are not 80 independent appliances.'],
['Rejection','Score >=0.60 and top-two margin >=0.10; heuristic, not calibrated confidence or validated unseen-class detection.'],
['Deployment','50 Hz isolated ON events only. Mixed loads, OFF events and local sensor accuracy are not validated.'],
['Feature mismatch','Public DC baseline uses first 60 ms; logger uses pre-event 200 ms. Onset and analog acquisition also differ.'],
['KettleSummary','Existing 89-kettle comparison table. Different extraction: medians of five 200 ms least-squares windows in seconds 1-2. Not training input.'],
['Raw samples','Workbook contains feature summaries, not all 20,016,990 kettle waveform samples. Raw CSV export is separate.'],
['Report','kettle_validation_lab/whited_model/reports/report.json; predictions.csv; verification.json.'],
['Excluded rows','AllRecordings retains every source recording with its exclusion status/reason; excluded classes are listed in report.json.']];
notes.getRange(`A1:B${sourceRows.length}`).values=sourceRows;
notes.getRange(`A1:B${sourceRows.length}`).format.font={name:'Arial',size:11};
notes.getRange(`A1:A${sourceRows.length}`).format.columnWidth=25;
notes.getRange(`B1:B${sourceRows.length}`).format.columnWidth=105;
notes.getRange(`A1:B${sourceRows.length}`).format.wrapText=true;
notes.getRange(`A1:B${sourceRows.length}`).format.rowHeight=42;
notes.getRange('A1:B1').format={fill:'#24445C',font:{bold:true,color:'#FFFFFF'}};
notes.freezePanes.freezeRows(1);
wb.recalculate();
console.log((await wb.inspect({kind:'table',range:'Results!A4:B17',tableMaxRows:14,tableMaxCols:2,maxChars:2000})).ndjson);
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NUM!|#NAME\\?',options:{useRegex:true,maxResults:20},maxChars:1000});
console.log(errors.ndjson);
const preview=await wb.render({sheetName:'Results',range:'A1:E35',scale:1,format:'png'});
await fs.writeFile(path.join(out,'results_preview.png'),new Uint8Array(await preview.arrayBuffer()));
const file=await SpreadsheetFile.exportXlsx(wb);
await file.save(path.join(out,'WHITED_Model_and_Kettle_Data.xlsx'));
await fs.writeFile(path.join(out,'workbook_checks.json'),JSON.stringify(inspections,null,2));
console.log('Workbook saved',inspections);
