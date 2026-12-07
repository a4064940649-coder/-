var dt;
let option = {}; //FB10009 option


$(function () {
    $('#Search-TaxAct').change(function (event) {
        if ($(this).val() != "請選擇")
            FB10008();

        $("#Search-TaxVer").empty().append(new Option("請選擇", "請選擇"));
        $("#Search-Chapter").empty().append(new Option("請選擇", "請選擇"));
        $("#Search-Article").empty().append(new Option("請選擇", "請選擇"));
    })

    $('#Search-TaxVer').change(function (event) {
        if ($(this).val() != "請選擇")
            FB10009();

        $("#Search-Chapter").empty().append(new Option("請選擇", "請選擇"));
        $("#Search-Article").empty().append(new Option("請選擇", "請選擇"));
    });

    $('#Search-Chapter').change(function (event) {
        $("#Search-Article").empty().append(new Option("請選擇", "請選擇"));
        let option_Article = option.filter(item => item.Chapter == $("#Search-Chapter").val()).map(item2 => item2.Article);
        option_Article.forEach(item => {
            $('#Search-Article').append(new Option(item, item));
        });
    });


    // 函令內容條件
    $('.condition-select').change(function (event) {
        var $input = $(this).next();
        if ($(this).val() == 0) {
            $input.prop('disabled', true).val('');
        }
        else {
            $input.prop('disabled', false);
        }
    });

    FB10051();
});

function initDT() {
    if (dt != null) dt.destroy();

    dt = $('#FB100-dt').DataTable({
        lengthMenu: [10, 25, 50, 100],
        autowidth: false,
        columns: [
            { data: 'TaxAct', width: '4%' },
            { data: 'TaxVer', width: '8%' },
            { data: 'Chapter', width: '6%' },
            {
                data: 'Article', width: '13%',
                render: (d, t, r, m) => `<a href=/FB/FB110/${r.TaxSN} title="前往法條" target="_blank" rel="noopener noreferrer">${d}(另開新視窗)</a>`
            },
            { data: 'Cate', width: '4%' },
            {
                data: 'Title', width: '50%',
                render: (d, t, r, m) => d
                    ? `<a href="/FB/FB120/${r.TaxSN}" target="_blank" title="前往釋示函令" rel="noopener noreferrer">${d}(另開新視窗)</a>`
                    : ''
            },
            { data: 'Content', visible: false },
            { data: 'Terms', width: '5%' },
            { data: 'Subsection', width: '5%' },
            { data: 'Part', width: '5%' },
        ],
        dom: "<'row'<'col-sm-12 col-md'l><'page-jumping col-sm-12 col-md-auto py-1 py-sm-0'><'col-sm-12 col-md-auto'p>>" +
            "<'row'<'col-sm-12'tr>>" +
            "<'row'<'col-sm-12 col-md'i><'page-jumping col-sm-12 col-md-auto py-1 py-sm-0'><'col-sm-12 col-md-auto'p>>",
        drawCallback: function () {
            let pageInfo = this.api().page.info();
            var currentPage = pageInfo.page + 1;
            var numPages = pageInfo.pages;

            $('.table-page select').val(currentPage);
            if (numPages == 0) {
                $('.table-page select').empty().append('<option value="0">0</option>');
            } else if (numPages != $('.table-page select option').length) {
                $('.table-page select').empty();
                for (var i = 1; i <= numPages; i++) {
                    var selected = i === currentPage ? 'selected' : '';
                    $('.table-page select').append('<option ' + selected + ' value="' + i + '">' + i + '</option>');
                }
            }
        },
        initComplete: function () {
            var api = this.api();
            $('.table-page').appendTo('.page-jumping');
            $('.table-page select').change(function () {
                $('#selectedData').text('跳轉至 ' + parseInt(this.value) + '頁');
                $('#selectedModal').modal('show');
                dt.page(parseInt(this.value) - 1).draw(false);
            });
        },
        responsive: true,
        order: [],
        serverSide: true,
        ajax: function (d, callback, settings) {
            // 取得排序資訊
            let orderColumn = '';
            let orderDir = '';

            if (d.order && d.order.length > 0) {
                orderColumn = d.columns[d.order[0].column].data;
                orderDir = d.order[0].dir;
            }


            const data = {
                FunctionID: 'FB10001',
                ObjParams: {
                    ...new GetSearch(),
                    start: d.start,
                    length: d.length,
                    orderColumn: orderColumn,
                    orderDir: orderDir
                }
            };
            console.log(data)
            const success = function (res) {
                if (res.Code === '1') {
                    const Result = res.Data?.Table || [];

                    if (!Result.length) {
                        Swal.fire({
                            icon: 'warning',
                            title: '查無資料',
                            showCloseButton: true,
                        });
                    }

                    $("#FB100-dt").closest('.d-none').removeClass("d-none").resize();

                    callback({
                        draw: d.draw || 1,
                        recordsTotal: Result.length ? Result[0].TotalCount : 0,
                        recordsFiltered: Result.length ? Result[0].TotalCount : 0,
                        data: Result
                    });
                }
            }

            ajaxPost('/Api/GetData', data, success);
        },
    });
}


function GetSearch() {
    this.TaxAct = $("#Search-TaxAct").val();
    this.TaxVer = $("#Search-TaxVer").val();
    this.Chapter = $("#Search-Chapter").val();
    this.Article = $("#Search-Article").val().replaceAll("_", "");
    this.Content = $("#Search-Content").val().trim();
    this.Operator01 = $("#Search-Operator01").val();
    this.Content01 = $("#Search-Content01").val().trim();
    this.Operator02 = $("#Search-Operator02").val();
    this.Content02 = $("#Search-Content02").val().trim();

}

// 查詢
function FB10001() {
    initDT();
}

// 重設
function FB10002() {
    $('#Search-TaxAct').val('請選擇');
    $('#Search-TaxVer').empty().append(new Option('請選擇', '請選擇'));
    $('#Search-Chapter').empty().append(new Option('請選擇', '請選擇'));
    $('#Search-Article').empty().append(new Option('請選擇', '請選擇'));
    $('#Search-Content').val('');
    $('#Search-Operator01').val(0);
    $('#Search-Content01').val('');
    $('#Search-Operator02').val(0);
    $('#Search-Content02').val('');
}

// 匯出
function FB10003() {
    const data = Array.from(dt.rows().data());
    if (data.length == 0) {
        Swal.fire('匯出為對查詢結果匯出ods檔，\n請先進行查詢。', '', 'warning');
        return;
    }
    const ws = XLSX.utils.json_to_sheet(Array.from(dt.rows().data()).map(x =>
        Object.assign({
            '稅目': x['TaxAct'].replace('\r', ''),
            '法令彙編版本': x['TaxVer'].replace('\r', ''),
            '法規章節': x['Chapter'].replace('\r', ''),
            '法條': x['Article'].replace('\r', ''),
            '分類': x['Cate'].replace('\r', ''),
            '釋示函令標題': x['Title'].replace('\r', ''),
            '函令內容': x['Content'].replace('\r', ''),
            '款(類)次': x['Terms'],
            '則次': x['Subsection'],
            '彙編版本': x['Part'].replace('\r', ''),
        })
    ));
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, '查詢結果');
    XLSX.writeFile(wb, `查詢結果匯出 ${new Date().toLocaleString()}.ods`);
}

// 第一選項變更後查詢第二選項
function FB10008() {
    const url = '/Api/GetData';
    const data = {
        FunctionID: thisFuncName(),
        ObjParams: {
            TaxAct: $("#Search-TaxAct").val()
        },
    };
    const success = function (res) {
        if (res.Code == '1') {
            $('#Search-TaxVer').append(new Option(res.Data.Table[0].TaxVer, res.Data.Table[0].TaxVer))
            $('#Search-TaxVer').val(res.Data.Table[0].TaxVer);
            FB10009();
        }
    }
    ajaxPostGetOption(url, data, success)
}

// 第二選項變更
function FB10009() {
    const url = '/Api/GetData';
    const data = {
        FunctionID: thisFuncName(),
        ObjParams: new GetSearch()
    };
    const success = function (res) {
        if (res.Code == '1') {
            option = res.Data.Table;
            let Chapter_ = res.Data.Table.map(item => item.Chapter);
            Chapter = [...new Set(Chapter_)];


            $('#Search-Chapter').empty().append(new Option("請選擇", "請選擇"));
            Chapter.forEach(item => {
                $('#Search-Chapter').append(new Option(item, item))
            });

            $('#Search-Article').empty().append(new Option("請選擇", "請選擇"));

            res.Data.Table.forEach(item => {
                $('#Search-Article').append(new Option(item.Article, item.Article))
            });
        }
    }
    ajaxPostGetOption(url, data, success)
}

function FB10051() {
    const url = '/Api/GetData';
    const data = {
        FunctionID: thisFuncName(),
        ObjParams: {},
    };
    const success = function (res) {
        if (res.Code == '1') {
            // 選項
            res.Data.Table.forEach(item => {
                $('#Search-TaxAct').append(new Option(item.Value1, item.Value1))
            });

            // 查詢說明
            $('#ContentValue').html(res.Data.Table1[0].ContentValue);
            $('#ContentValue a').each(function () {
                $(this).append('(另開新視窗)'); // 添加文字 "(另開新視窗)"
            });


        }
    }
    ajaxPostGetOption(url, data, success)
}


$(document).ready(function () {
    $('#FB100-dt').on('length.dt', function (e, settings, len) {
        $('#selectedData').text('顯示 ' + len + ' 項查詢結果');
        $('#selectedModal').modal('show');
    });
});
