import { Component, Inject } from '@angular/core';
import { MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { MatListModule } from '@angular/material/list';
import { CommonModule } from '@angular/common'; // 👈 Import CommonModule

@Component({
  selector: 'app-create-dialog',
  standalone: true,
  imports: [CommonModule, MatListModule, MatDialogModule], // 👈 Include CommonModule here
  template: `
    <h1 mat-dialog-title>Topics for New Tickets</h1>
    <mat-selection-list>
      <mat-list-option *ngFor="let topic of data">
        {{ topic }}
      </mat-list-option>
    </mat-selection-list>
    <button mat-raised-button color="primary" mat-dialog-close>Close</button>
  `
})
export class CreateDialogComponent {
  constructor(@Inject(MAT_DIALOG_DATA) public data: string[]) {}
}
